import express from 'express';
import { createServer } from 'node:http';
import { networkInterfaces } from 'node:os';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { existsSync } from 'node:fs';
import { Server } from 'socket.io';
import { Room, rooms } from './rooms.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(__dirname, '..');

// three.js: node_modules in dev/Render; the packaged desktop app ships it in resources/three
// (electron-builder strips "examples" folders from node_modules, which hold the addons we need).
const THREE_DIR = [path.join(root, 'node_modules/three'), process.resourcesPath && path.join(process.resourcesPath, 'three')]
  .find((d) => d && existsSync(path.join(d, 'examples/jsm/controls/OrbitControls.js'))) || path.join(root, 'node_modules/three');

const MAX_ROOMS = 500;

// Build the HTTP + Socket.IO game server. Used standalone (`npm start`, Render, Docker)
// and embedded inside the desktop/Steam app.
// relay: { port, username, credential } of the desktop app's webcam relay (TURN), if any.
export function createGameServer({ relay } = {}) {
  const app = express();
  app.disable('x-powered-by');

  // The desktop app serves its UI from a local port but may play on the online server,
  // so allow cross-origin reads of the tiny public API. (No cookies or auth are used.)
  app.use('/api', (_req, res, next) => { res.set('Access-Control-Allow-Origin', '*'); next(); });
  app.use(express.static(path.join(root, 'public'), { extensions: ['html'] }));
  app.use('/vendor/three', express.static(THREE_DIR, { maxAge: '7d' }));
  app.use('/vendor/fontsource', express.static(path.join(root, 'node_modules/@fontsource'), { maxAge: '30d' }));

  // Tiles and scoring are shared with the browser (tile names, "you're ready" hints).
  for (const f of ['tiles.js', 'scoring.js']) {
    app.get(`/shared/${f}`, (_req, res) => res.type('application/javascript').sendFile(path.join(__dirname, f)));
  }

  app.get('/healthz', (_req, res) => res.json({ ok: true, rooms: rooms.size }));

  // ICE servers for WebRTC. STUN works for most home networks; set TURN_* env vars
  // if some friends can't see/hear each other (strict NATs, corporate/mobile networks).
  app.get('/api/ice', (_req, res) => {
    const iceServers = [{ urls: ['stun:stun.l.google.com:19302', 'stun:stun1.l.google.com:19302'] }];
    if (process.env.TURN_URL) {
      iceServers.push({
        urls: process.env.TURN_URL.split(',').map((s) => s.trim()),
        username: process.env.TURN_USERNAME || '',
        credential: process.env.TURN_CREDENTIAL || '',
      });
    }
    // The desktop app runs a webcam relay; players build its address themselves (guests reach it
    // through their own Steam tunnel port), so only the credentials are shared here.
    res.json(relay ? { iceServers, relay } : { iceServers });
  });

  app.get('/api/room/:code', (req, res) => {
    const r = rooms.get(String(req.params.code).toUpperCase());
    if (!r) return res.status(404).json({ exists: false });
    res.json({ exists: true, players: [...r.members.values()].filter((m) => m.connected).length });
  });

  const server = createServer(app);
  const io = new Server(server, { maxHttpBufferSize: 1e6, pingInterval: 10000, pingTimeout: 20000, cors: { origin: true } });

  io.on('connection', (socket) => {
    let room = null;
    let member = null;

    const reply = (cb, err, extra = {}) => typeof cb === 'function' && cb(err ? { ok: false, error: err } : { ok: true, ...extra });
    // Anyone can send anything here (on Steam the server runs inside a player's game), and an
    // exception that escapes a socket handler ends the process, so every handler goes through this.
    const safe = (fn) => (...args) => {
      const cb = typeof args[args.length - 1] === 'function' ? args.pop() : null;
      const data = args[0] && typeof args[0] === 'object' ? args[0] : {};
      try { fn(data, cb); } catch (e) { console.error(e); reply(cb, 'Server error'); }
    };
    const guard = (fn) => (...args) => {
      const cb = typeof args[args.length - 1] === 'function' ? args.pop() : null;
      if (!room || !member || room.members.get(member.key) !== member) return reply(cb, 'Not in a room');
      try { reply(cb, fn(...args)); } catch (e) { console.error(e); reply(cb, 'Server error'); }
    };

    const enter = (r, { name, key, steamId }, cb) => {
      if (typeof key !== 'string' || key.length < 16 || key.length > 64) return reply(cb, 'Bad client key');
      if (room && room !== r && member) room.leave(member);
      room = r;
      member = r.join(socket, key, name, typeof steamId === 'string' ? steamId : null);
      reply(cb, null, { code: r.code, pid: member.pid });
    };

    socket.on('create', safe((data, cb) => {
      if (rooms.size >= MAX_ROOMS) return reply(cb, 'The server is full right now. Try again in a few minutes.');
      if (typeof data.key !== 'string' || data.key.length < 16 || data.key.length > 64) return reply(cb, 'Bad client key');
      const r = new Room(io, data.settings);
      enter(r, data, cb);
    }));

    socket.on('join', safe((data, cb) => {
      const r = rooms.get(String(data.code || '').toUpperCase().trim());
      if (!r) return reply(cb, 'No table with that code. Check the code and try again.');
      if (r.members.size >= 16 && !r.members.has(data.key)) return reply(cb, 'That table is full.');
      if (r.isBanned(data.key, data.steamId)) return reply(cb, 'The host removed you from this table.');
      enter(r, data, cb);
    }));

    socket.on('sit', guard((d) => room.requestSeat(member, Number(d?.seat))));
    socket.on('stand', guard(() => room.requestStand(member)));
    socket.on('start', guard(() => room.start(member)));
    socket.on('pause', guard(() => room.pause(member)));
    socket.on('act', guard((d) => room.act(member, String(d?.action), { tile: d?.tile, tiles: d?.tiles })));
    socket.on('sitout', guard((d) => room.setSittingOut(member, d?.value)));
    socket.on('settings', guard((d) => room.updateSettings(member, d || {})));
    socket.on('kick', safe((d, cb) => {
      if (!room || !member) return reply(cb, 'Not in a room');
      const target = room.memberByPid(String(d.pid || ''));
      const steamId = target?.steamId || null;
      reply(cb, room.kick(member, String(d.pid || '')), { steamId });
    }));
    socket.on('listed', guard((d) => room.setListed(member, !!d?.on)));
    socket.on('addBot', guard((d) => room.hostAddBot(member, String(d?.level || 'medium'))));
    socket.on('removeBot', guard((d) => room.hostRemoveBot(member, String(d?.pid || ''))));
    socket.on('botFill', guard((d) => room.hostBotFill(member, Number(d?.count) || 0, String(d?.level || 'medium'))));
    socket.on('chat', guard((d) => room.userChat(member, d?.text)));
    socket.on('media', guard((d) => room.setMedia(member, d)));
    socket.on('rtc', guard((d) => room.relaySignal(member, d?.to, d?.data)));
    socket.on('reaction', guard((d) => {
      const emoji = String(d?.emoji || '').slice(0, 8);
      const now = Date.now();
      if (now - (member.lastReaction || 0) < 250) return;
      member.lastReaction = now;
      if (emoji) io.to(room.code).emit('reaction', { pid: member.pid, emoji });
    }));
    socket.on('leave', guard(() => { room.leave(member); socket.leave(room.code); room = null; member = null; }));

    socket.on('disconnect', () => {
      if (room && member && member.socketId === socket.id) room.disconnect(member);
    });
  });

  return { app, server, io };
}

// Start listening. port 0 = pick a free port. Resolves with the actual port.
export function startServer({ port = Number(process.env.PORT) || 3000, host, quiet = false, relay } = {}) {
  const { server, io } = createGameServer({ relay });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, host, () => {
      const actual = server.address().port;
      if (!quiet) {
        console.log(`\n  🀄 High Roller Mahjong running on http://localhost:${actual}`);
        for (const list of Object.values(networkInterfaces())) {
          for (const ni of list || []) {
            if (ni.family === 'IPv4' && !ni.internal) console.log(`    LAN: http://${ni.address}:${actual}  (camera/mic need HTTPS or localhost)`);
          }
        }
        console.log('');
      }
      resolve({ port: actual, server, io, close: () => new Promise((r) => { io.close(); server.close(() => r()); }) });
    });
  });
}

// Run directly: `node server/index.js`
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  startServer().catch((e) => { console.error(e); process.exit(1); });
}
