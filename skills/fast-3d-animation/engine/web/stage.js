// Plays the frozen scene. Each film frame is the average of several quick passes, each from a slightly different moment, lens point and lamp point.
import * as T from 'three'
import { finishing } from './finish.js'
import { build, half } from './world.js'
import { lamps } from './lamps.js'
import { patch, SKY } from './surface.js'

const json = async u => { const r = await fetch(u); if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json() }
const film = await json('/film/scene.json'), look = await json('/film/look.json'), Q = new URLSearchParams(location.search), K = +(Q.get('scale') || 1), even = x => 2 * Math.round(x * K / 2)
const W = even(film.width), H = even(film.height), canvas = document.querySelector('canvas'), R = new T.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' })
R.setSize(W, H, false); R.autoClear = false; R.outputColorSpace = T.LinearSRGBColorSpace; R.toneMapping = T.NoToneMapping; R.shadowMap.enabled = true; R.shadowMap.type = T.PCFShadowMap; R.info.autoReset = false
const gl = R.getContext(); gl.getExtension('EXT_color_buffer_float'); gl.getExtension('EXT_float_blend'); gl.getExtension('OES_texture_float_linear')
const lut = Object.assign(new T.Data3DTexture(new Uint16Array(await (await fetch('/film/look.bin')).arrayBuffer()), 64, 64, 64), { format: T.RGBAFormat, type: T.HalfFloatType, minFilter: T.LinearFilter, magFilter: T.LinearFilter, needsUpdate: true })
const F = finishing(R, W, H, lut), radical = (i, b) => { let f = 1, x = 0; while (i) { f /= b; x += f * (i % b); i = Math.floor(i / b) } return x }
if (film.room) { SKY.roomOn.value = 1; SKY.roomLow.value.set(...film.room.low); SKY.roomHigh.value.set(...film.room.high); SKY.roomEye.value.set(...film.room.eye) }
F.U.vignette.value = look.vignette || 0

const scene = new T.Scene(), ball = { mapping: T.EquirectangularReflectionMapping, wrapS: T.RepeatWrapping }
scene.environment = new T.PMREMGenerator(R).fromEquirectangular(await half('around.bin', ...film.around, ball)).texture; scene.background = await half('sky.bin', ...film.sky, ball)
const world = await build(film, scene), setLamps = lamps(film, scene, look.shadowSize || 2048)
let extra = null
if (look.extra) extra = await (await import('/film/extra.js')).default({ T, scene, film, patch, movers: world.movers, random: seed => { let s = seed * 9301 + 1; return () => { s = (s * 1664525 + 1013904223) % 4294967296; return s / 4294967296 } } })

// One layer on its own, for finding faults and for explaining: colors = no light at all, stored = only the light Blender saved
const SHOW = Q.get('show')
if (SHOW) scene.traverse(o => { if (!o.isMesh) return; o.material = [o.material].flat().map(m => {
  if (SHOW === 'colors') return new T.MeshBasicMaterial({ color: m.color, map: m.map, side: T.DoubleSide })
  m.color.set(.8, .8, .8); m.map = m.emissiveMap = null; m.emissiveIntensity = 0; m.roughness = 1; m.metalness = 0; m.roughnessMap = m.metalnessMap = m.normalMap = null; m.needsUpdate = true; return m }) })

/* ---------- what moving things take away from the sky light ---------- */
const skyRT = new T.WebGLRenderTarget(1024, 1024, { depthTexture: new T.DepthTexture(1024, 1024, T.FloatType) }), skyCam = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1), flat = new T.MeshBasicMaterial({ side: T.DoubleSide, colorWrite: false }), box = new T.Box3(), sphere = new T.Sphere(), moved = new T.Scene(), BIAS = new T.Matrix4().set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1)
SKY.skyMap.value = skyRT.depthTexture; for (const t of [skyRT.depthTexture]) t.minFilter = t.magFilter = T.NearestFilter
function skyShadow(p, n) {
  SKY.skyOn.value = 0; if (!film.moving || look.skyShadow === 0 || n < 4) return
  box.makeEmpty(); for (const o of world.movers.children) if (o.visible) { if (o.isInstancedMesh) o.computeBoundingBox(); else o.geometry.boundingBox || o.geometry.computeBoundingBox(); box.union(B2.copy(o.isInstancedMesh ? o.boundingBox : o.geometry.boundingBox).applyMatrix4(o.matrixWorld)) }
  if (box.isEmpty()) return; box.getBoundingSphere(sphere)
  const u = (p + .5) / n, a = 2.39996 * p, r = Math.sqrt(u) * .97, reach = sphere.radius * 1.15, c = sphere.center; DIR.set(r * Math.cos(a), Math.sqrt(1 - r * r), r * Math.sin(a))    // spread over the sky, more from above
  Object.assign(skyCam, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0, far: reach * 12 }); skyCam.position.copy(c).addScaledVector(DIR, reach * 1.1); skyCam.up.set(0, 0, 1); skyCam.lookAt(c); skyCam.updateProjectionMatrix(); skyCam.updateMatrixWorld()
  const parent = world.movers.parent; moved.add(world.movers); moved.overrideMaterial = flat; R.setRenderTarget(skyRT); R.clear(); const auto = R.shadowMap.enabled; R.shadowMap.enabled = false; R.render(moved, skyCam); R.shadowMap.enabled = auto; parent.add(world.movers)
  SKY.skyMat.value.copy(BIAS).multiply(skyCam.projectionMatrix).multiply(skyCam.matrixWorldInverse); SKY.skyOn.value = 1; SKY.skyStep.value = 2.5 / 1024; SKY.skyBias.value = (reach * 2 / 1024 * 4 + .002) / (reach * 12)
}
const B2 = new T.Box3(), DIR = new T.Vector3()

/* ---------- camera ---------- */
const cam = new T.PerspectiveCamera(), side = new T.Vector3(), up = new T.Vector3(), fwd = new T.Vector3(), C0 = new T.Matrix4(), C1 = new T.Matrix4(), q0 = new T.Quaternion(), q1 = new T.Quaternion(), one = new T.Vector3()
function aim(i, j, u, p, n) {
  const a = film.cameras[i], b = film.cameras[j].id === a.id ? film.cameras[j] : a, mix = (x, y) => x + (y - x) * u, [hx, hy] = a.half.map((x, k) => mix(x, b.half[k])), [mx, my] = a.mid.map((x, k) => mix(x, b.mid[k])), h = [2, 3, 5, 7].map(k => (radical(p + 1, k) + .5 / n) % 1)
  C0.fromArray(a.m); C1.fromArray(b.m); C0.decompose(cam.position, q0, one); C1.decompose(side, q1, one); cam.position.lerp(side, u); cam.quaternion.copy(q0).slerp(q1, u); cam.near = a.near; cam.far = Math.min(a.far, 1e5)
  const focus = mix(a.focus, b.focus) || 1e6, r = mix(a.lens, b.lens) * Math.sqrt(h[2]), x = r * Math.cos(6.28318 * h[3]), y = r * Math.sin(6.28318 * h[3]), N = cam.near; cam.updateMatrixWorld(); side.setFromMatrixColumn(cam.matrixWorld, 0); up.setFromMatrixColumn(cam.matrixWorld, 1); fwd.setFromMatrixColumn(cam.matrixWorld, 2).negate()
  cam.position.addScaledVector(side, x).addScaledVector(up, y); cam.updateMatrixWorld(); cam.projectionMatrix.makePerspective((mx - hx) * N, (mx + hx) * N, (my + hy) * N, (my - hy) * N, N, cam.far); const P = cam.projectionMatrix.elements
  P[8] += (h[0] - .5) * 2 / W - x * P[0] / focus; P[9] += (h[1] - .5) * 2 / H - y * P[5] / focus; cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert()
  return { reach: mix(a.lens, b.lens) * W / 2 / hx, focus }
}

/* ---------- one film frame ---------- */
const near = { at: new T.Vector3(), radius: 1 }, whole = new T.Box3(new T.Vector3(...film.box[0]), new T.Vector3(...film.box[1])).getBoundingSphere(new T.Sphere())
function pass(f, p, n) {
  const t = Math.min(film.frames - 1, Math.max(0, f + (n > 1 ? film.shutter * ((p + .5) / n - .5) : 0))), i = Math.floor(t), j = Math.min(film.frames - 1, i + 1), u = t - i
  world.pose(i, j, u); extra?.update?.(t / film.fps, t); scene.updateMatrixWorld(); const { reach, focus } = aim(i, j, u, p, n)
  const d = focus < 1e5 ? focus : Math.min(cam.position.distanceTo(whole.center), whole.radius); near.radius = look.shadowReach || Math.max(3, d * 2.5); near.at.copy(cam.position).addScaledVector(fwd, d); setLamps(i, j, u, radical(p + 1, 2), radical(p + 1, 3), near); if (SHOW === 'stored') scene.traverse(o => { if (o.isLight) o.intensity = 0 }); skyShadow(p, n)
  R.setRenderTarget(F.passRT); R.setClearColor(0, 1); R.clear(); R.render(scene, cam); F.add(1 / n, reach * 1.5 / Math.sqrt(n), focus, n > 1 ? 40 : 0, cam, p * 1.0001, { exposure: look.exposure ?? 1, tint: look.tint, bloom: look.bloom ?? 0 })
}
async function shoot(f, n) { R.info.reset(); F.begin(); for (let p = 0; p < n; p++) pass(f, p, n); F.end() }
const finish = async () => { const f = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush(); const ch = new MessageChannel(); while (gl.clientWaitSync(f, 0, 0) === gl.TIMEOUT_EXPIRED) await new Promise(r => { ch.port1.onmessage = r; ch.port2.postMessage(0) }); gl.deleteSync(f) }
window.still = async (f, n) => { await shoot(f, n); return canvas.toDataURL('image/png') }
window.speed = async (f, n, k = 6) => { await shoot(f, n); await finish(); const t = performance.now(); for (let i = 0; i < k; i++) await shoot(Math.min(film.frames - 1, f + i % 2), n); await finish(); return (performance.now() - t) / k }
window.record = async (from, to, n) => {
  let chunks = [], bad = null, sent = 0; const send = async () => { const b = new Blob(chunks); chunks = []; sent += b.size; await fetch('/save?' + Q.get('save'), { method: 'POST', body: b }) }
  const enc = new VideoEncoder({ output: c => { const b = new Uint8Array(c.byteLength); c.copyTo(b); chunks.push(b) }, error: e => { bad = e } }), level = W * H > 9e6 ? '3c' : W * H > 2.1e6 ? '34' : '2a'
  const wish = { codec: 'avc1.6400' + level, width: W, height: H, bitrate: 14.5 * W * H, framerate: film.fps, hardwareAcceleration: 'prefer-hardware', avc: { format: 'annexb' }, latencyMode: 'quality' }, hard = (await VideoEncoder.isConfigSupported(wish)).supported
  enc.configure(hard ? wish : { ...wish, hardwareAcceleration: 'no-preference' }); await shoot(from, n); await finish(); const t = performance.now()
  for (let i = from; i < to; i++) {
    await shoot(i, n); const f = new VideoFrame(canvas, { timestamp: Math.round((i - from) * 1e6 / film.fps), duration: Math.round(1e6 / film.fps) }); enc.encode(f, { keyFrame: (i - from) % 60 === 0 }); f.close(); while (enc.encodeQueueSize > 3) await new Promise(r => setTimeout(r, 1)); if (bad) throw bad
    if (i % 100 === 99) { await send(); console.info(`recorded ${i + 1 - from} of ${to - from} frames, ${((performance.now() - t) / (i + 1 - from)).toFixed(0)} ms each`) }
  }
  await enc.flush(); await finish(); const s = (performance.now() - t) / 1000; await send(); return { seconds: +s.toFixed(1), frames: to - from }
}
window.ready = true
