import http from 'node:http';
import { startServer } from '../../server/index.js';
import { rooms } from '../../server/rooms.js';
import { decide, makeBotProfile } from '../../server/bots.js';
await startServer({ port: 3311 });
const prof = makeBotProfile('hard');
http.createServer((q, r) => { const u = new URL(q.url, 'http://x'); const room = rooms.get(u.searchParams.get('code')); let d = null;
  try { d = decide(room.table, Number(u.searchParams.get('seat')), prof); } catch (e) { d = { err: String(e) }; } r.end(JSON.stringify(d)); }).listen(3312);
