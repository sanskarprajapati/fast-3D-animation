// Called by fast3d.py. Opens the film in a hidden Chrome and takes pictures of it, or records it straight to video.
import { createServer } from 'http'; import { randomBytes } from 'crypto'; import { existsSync, createReadStream, statSync, writeFileSync, createWriteStream, rmSync } from 'fs'; import { execFileSync } from 'child_process'; import path from 'path'; import { createRequire } from 'module'
const { film, mode, out, scale = 1, passes = 16, frames = [], from, to, fps, tools, show = '' } = JSON.parse(process.argv[2]), { chromium } = createRequire(path.join(tools, 'x.js'))('playwright-core'), here = import.meta.dirname, raw = out + '.h264', key = randomBytes(12).toString('hex')
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' }
const server = createServer((q, s) => {
  if (q.method === 'POST' && q.url !== '/save?' + key) { s.writeHead(403); return s.end() }
  if (q.method === 'POST') return q.pipe(createWriteStream(raw, { flags: 'a' })).on('finish', () => s.end())
  let u; try { u = path.normalize(decodeURIComponent(q.url.split('?')[0])) } catch { s.writeHead(400); return s.end() }
  const file = u === '/' ? path.join(here, 'web/index.html') : u.startsWith('/film/') ? path.join(film, existsSync(path.join(film, 'data', u.slice(6))) ? 'data' : '', u.slice(6)) : u.startsWith('/web/') ? path.join(here, u) : null; let st; try { st = statSync(file) } catch { s.writeHead(404); return s.end() }
  s.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream', 'content-length': st.size, 'cache-control': 'no-store' }); createReadStream(file, { highWaterMark: 1 << 20 }).pipe(s)
}).listen(0, '127.0.0.1'); await new Promise(r => server.on('listening', r))
const browser = await chromium.launch({ ...(process.env.CHROME ? { executablePath: process.env.CHROME } : { channel: 'chrome' }), headless: true, args: [...(process.platform === 'darwin' ? ['--use-angle=metal'] : []), '--enable-gpu', '--ignore-gpu-blocklist'] })
try {
  const p = await browser.newPage(); let errors = 0; const dead = new Promise((_, no) => p.on('pageerror', e => no(new Error('page: ' + (e.stack || e.message))))); dead.catch(() => {})
  p.on('console', m => { if (/error|warning/.test(m.type()) && errors++ < 10 || m.type() === 'info') console.log(m.type() === 'info' ? '' : m.type().toUpperCase(), m.text().slice(0, 1800)) })
  const go = x => Promise.race([dead, p.evaluate(x)]); await p.goto(`http://127.0.0.1:${server.address().port}/?scale=${scale}&show=${show}&save=${key}`); await Promise.race([dead, p.waitForFunction('window.ready', null, { timeout: 300000 })])
  const snap = async (f, file) => writeFileSync(file, Buffer.from((await go(`still(${f},${passes})`)).split(',')[1], 'base64'))
  if (mode === 'still') for (const f of frames) { const file = out.replace('{frame}', String(f).padStart(4, '0')); await snap(f, file); console.log(file) }
  if (mode === 'speed') console.log(JSON.stringify({ ms: await go(`speed(${frames[0]},${passes})`) }))
  if (mode === 'record') { rmSync(raw, { force: true }); const r = await go(`record(${from},${to},${passes})`); execFileSync('ffmpeg', ['-y', '-v', 'error', '-r', String(fps), '-i', raw, '-c', 'copy', '-movflags', '+faststart', out]); rmSync(raw); console.log(JSON.stringify(r)) }
} catch (e) { console.log('FAILED', e.message); process.exitCode = 1 } finally { await browser.close(); server.close() }
