// Room-level behaviour: hostile messages, seats changing hands, autopilot and clocks.
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { io } from 'socket.io-client';
import { startServer } from '../server/index.js';
import { Room, rooms } from '../server/rooms.js';

process.env.MJ_BOT_SPEED = '20';
after(() => { for (const r of rooms.values()) r.destroy(); });

// A Room with a stand-in for Socket.IO.
function makeRoom(settings = {}) {
  const sent = [];
  const fake = { to: () => ({ emit: (ev, d) => sent.push([ev, d]) }), sockets: { sockets: new Map() } };
  const room = new Room(fake, settings);
  let n = 0;
  const join = (name) => { const id = `s${++n}`; return room.join({ id, join() {}, emit() {} }, `key-${name}-0123456789`, name); };
  return { room, join, sent };
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 6000) { const t = Date.now(); while (!fn()) { if (Date.now() - t > ms) return false; await wait(10); } return true; }
const total = (t) => t.seats.reduce((a, p) => a + (p ? p.points : 0), 0);

test('malformed messages never take the server down', async () => {
  const srv = await startServer({ port: 0, quiet: true });
  const c = io(`http://127.0.0.1:${srv.port}`, { transports: ['websocket'] });
  await new Promise((r) => c.on('connect', r));
  const junk = [null, 1, 'x', [], { settings: null }, { key: 'k'.repeat(20), name: { toString: 1 } }, { code: { toString: 1 } }, { pid: null }];
  const evs = ['create', 'join', 'kick', 'act', 'sit', 'settings', 'chat', 'media', 'rtc', 'reaction', 'botFill', 'addBot', 'sitout', 'leave'];
  for (const inRoom of [false, true]) {
    if (inRoom) assert.ok((await c.emitWithAck('create', { name: 'A', key: 'k'.repeat(20) })).ok);
    for (const ev of evs) for (const j of junk) { if (inRoom && ['create', 'join', 'leave'].includes(ev)) continue; c.emit(ev, j); c.emit(ev, j, () => {}); }
  }
  c.emit('create'); c.emit('act', { action: 'chow', tiles: { length: 9 } });
  assert.equal((await (await fetch(`http://127.0.0.1:${srv.port}/healthz`)).json()).ok, true);
  assert.ok(c.connected);
  c.close();
  await srv.close();
});

test('removing the bot whose turn it is does not freeze the hand', async () => {
  const { room, join } = makeRoom();
  const host = join('Host');
  room.start(host);
  assert.ok(await until(() => room.table.phase === 'turn'));
  const t = room.table;
  // Play until it's a bot's turn.
  assert.ok(await until(() => {
    if (t.phase === 'turn' && t.toAct === host.seat) room.act(host, 'discard', { tile: t.seats[host.seat].hand[0] });
    else if (t.legalActions(host.seat)) room.act(host, 'pass');
    return t.phase === 'turn' && t.toAct !== host.seat;
  }));
  const before = t.discardCount;
  assert.equal(room.hostRemoveBot(host, room.memberBySeat(t.toAct).pid), null);
  assert.ok(await until(() => t.discardCount > before || t.phase === 'over', 5000), 'autopilot took over');
  room.destroy();
});

test('standing up between hands refills the seat and keeps its points', () => {
  const { room, join } = makeRoom();
  const a = join('Ann'); const b = join('Bob');
  room.start(a);
  room.newGameIfNeeded();
  const t = room.table;
  t.seats[b.seat].points += 700; t.seats[a.seat].points -= 700;
  const seat = b.seat;
  room.requestStand(b);
  assert.ok(t.seats[seat], 'a bot filled the seat');
  assert.equal(t.seats[seat].points, 5700);
  assert.equal(total(t), 20000);
  // ...and Bob can take a bot's seat back.
  assert.equal(room.requestSeat(b, seat), null);
  assert.ok(b.seat >= 0);
  assert.equal(total(t), 20000);
  room.destroy();
});

test('joining while results are showing does not replace the winner', async () => {
  const { room, join } = makeRoom();
  const a = join('Ann');
  room.start(a);
  assert.ok(await until(() => room.table.phase === 'turn'));
  const names = room.table.seats.map((p) => p.name);
  room.table.drawGame();
  room.afterChange();
  const b = join('Bob');
  assert.deepEqual(room.table.seats.map((p) => p.name), names);
  assert.ok(b.wantsSeat);
  room.leave(a);
  assert.deepEqual(room.table.seats.map((p) => p.name), names, 'results still name everyone');
  room.destroy();
});

test('coming back cancels the autopilot', async () => {
  const { room, join } = makeRoom();
  const a = join('Ann'); join('Bob');
  room.start(a);
  const t = room.table;
  assert.ok(await until(() => t.phase === 'turn'));
  t.toAct = a.seat; t.lastDraw = null; t.discardCount = 1; // Ann's decision
  if (t.seats[a.seat].hand.length < 14) t.seats[a.seat].hand.push(0);
  room.setSittingOut(a, true);
  room.setSittingOut(a, false);
  const n = t.discardCount;
  await wait(900);
  assert.equal(t.discardCount, n, 'nothing was played for her');
  room.destroy();
});

test('no clock alone against bots; a clock once someone else is there', async () => {
  const { room, join } = makeRoom();
  const a = join('Ann');
  room.start(a);
  const t = room.table;
  assert.ok(await until(() => { const l = t.legalActions(a.seat); if (l?.type === 'claim') room.act(a, 'pass'); return t.phase === 'over' || l?.type === 'turn'; }, 10000));
  if (t.phase !== 'over') {
    assert.equal(room.deadline, 0);
    join('Bob');
    assert.ok(room.deadline > Date.now());
  }
  room.destroy();
});

test('changing the bot level applies to bots already seated; unit waits for the next game', () => {
  const { room, join } = makeRoom();
  const a = join('Ann');
  room.newGameIfNeeded();
  room.hostBotFill(a, 4, 'hard');
  assert.ok(room.bots().every((b) => b.bot.level === 'hard'));
  room.updateSettings(a, { unit: 50 });
  assert.equal(room.table.unit, 10);
  room.destroy();
});
