// ViuFly relay: forwards encrypted messages between devices in the same room.
// The server never receives the encryption key.
import http from 'node:http';
import { randomUUID } from 'node:crypto';
import { WebSocketServer } from 'ws';
import { createClient } from 'redis';

const REDIS_URL = process.env.REDIS_URL || process.env.KV_URL;
const rooms = new Map(); // room -> Set<socket> on this instance
let redisReady;

function deliver(room, from, data) {
  for (const ws of rooms.get(room) ?? []) {
    if (ws.id !== from && ws.readyState === ws.OPEN) ws.send(data);
  }
}

// Redis links devices that land on different function instances.
function redis() {
  if (!REDIS_URL) return null;
  redisReady ??= (async () => {
    const pub = createClient({ url: REDIS_URL });
    const sub = pub.duplicate();
    pub.on('error', (e) => console.error('redis', e.message));
    sub.on('error', (e) => console.error('redis', e.message));
    await Promise.all([pub.connect(), sub.connect()]);
    return { pub, sub };
  })().catch((e) => {
    redisReady = undefined;
    throw e;
  });
  return redisReady;
}

const onRedis = (message, channel) => {
  const { from, data } = JSON.parse(message);
  deliver(channel.slice('viufly:'.length), from, data);
};

const server = http.createServer((req, res) => {
  res.writeHead(200, { 'content-type': 'application/json' });
  res.end(JSON.stringify({ ok: true, redis: Boolean(REDIS_URL) }));
});

const wss = new WebSocketServer({ server, maxPayload: 256 * 1024 });

wss.on('connection', async (ws, req) => {
  const room = new URL(req.url, 'http://x').searchParams.get('room') ?? '';
  if (!/^[0-9a-f]{64}$/.test(room)) return ws.close(1008, 'bad room');
  ws.id = randomUUID();

  ws.on('message', async (raw) => {
    const data = raw.toString();
    try {
      const r = await redis();
      if (r) await r.pub.publish(`viufly:${room}`, JSON.stringify({ from: ws.id, data }));
      else deliver(room, ws.id, data);
    } catch (e) {
      console.error('publish failed', e.message);
    }
  });

  ws.on('close', async () => {
    const set = rooms.get(room);
    set?.delete(ws);
    if (set && set.size === 0) {
      rooms.delete(room);
      try {
        await (await redis())?.sub.unsubscribe(`viufly:${room}`);
      } catch (e) {
        console.error('unsubscribe failed', e.message);
      }
    }
  });

  const isNew = !rooms.has(room);
  if (isNew) rooms.set(room, new Set());
  rooms.get(room).add(ws);
  try {
    if (isNew) await (await redis())?.sub.subscribe(`viufly:${room}`, onRedis);
  } catch (e) {
    console.error('subscribe failed', e.message);
    ws.close(1011, 'redis unavailable');
  }
});

export default server;
