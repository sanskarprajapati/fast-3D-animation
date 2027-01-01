// Reads what freeze.py wrote and puts everything in its place for any moment of the film.
import * as T from 'three'
import { material } from './surface.js'

const KIND = { float32: Float32Array, float16: Uint16Array, int8: Int8Array, uint32: Uint32Array }, files = new Map()
const get = async f => { if (!files.has(f)) files.set(f, fetch('/film/' + f).then(r => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.arrayBuffer() })); return files.get(f) }
const numbers = async a => new KIND[a.t](await get(a.f), a.o, a.n)
export const half = async (file, w, h, o = {}) => Object.assign(new T.DataTexture(new Uint16Array(await get(file)), w, h, T.RGBAFormat, T.HalfFloatType), { minFilter: T.LinearFilter, magFilter: T.LinearFilter, needsUpdate: true, ...o })

const A = new T.Matrix4(), B = new T.Matrix4(), M = new T.Matrix4(), pa = new T.Vector3(), pb = new T.Vector3(), qa = new T.Quaternion(), qb = new T.Quaternion(), sa = new T.Vector3(), sb = new T.Vector3()
/** The place between two frames. Turns along the shortest arc, so fast spins stay round. */
export function between(list, at, i, j, u, out) {
  A.fromArray(list, at + i * 16); if (u < 1e-4 || i === j) return out.copy(A)
  B.fromArray(list, at + j * 16); if (!A.elements[15] || !B.elements[15]) return out.copy(u < .5 ? A : B)
  A.decompose(pa, qa, sa); B.decompose(pb, qb, sb); M.compose(pa, qa, sa)
  if (M.elements.some((x, k) => Math.abs(x - A.elements[k]) > 1e-3 * (1 + Math.abs(x)))) return A.elements.forEach((x, k) => { out.elements[k] = x + (B.elements[k] - x) * u }), out   // skewed: mix the numbers
  return out.compose(pa.lerp(pb, u), qa.slerp(qb, u), sa.lerp(sb, u))
}

export async function build(film, scene) {
  const stored = film.stored ? await half('light.bin', film.stored, film.stored, { channel: 1 }) : null, movers = new T.Group(), tasks = []; scene.add(movers)
  for (const p of film.parts) {
    const g = new T.BufferGeometry(), still = p.kind === 'still', set = async (name, a, size, norm) => g.setAttribute(name, new T.BufferAttribute(await numbers(a), size, norm))
    await set('position', p.pos, 3); await set('normal', p.normal, 3, true); if (p.uv) await set('uv', p.uv, 2); if (p.uv1) await set('uv1', p.uv1, 2)
    g.setIndex(new T.BufferAttribute(await numbers(p.index), 1)); p.groups.forEach(([a, n], i) => g.addGroup(a, n, i))
    const mats = await Promise.all(p.groups.map(x => material(film.materials[x[2]], still ? stored : null))), places = p.places && await numbers(p.places), many = p.copies > 1
    const o = many ? new T.InstancedMesh(g, mats, p.copies) : new T.Mesh(g, mats); Object.assign(o, { name: p.name, castShadow: true, receiveShadow: true, frustumCulled: false, matrixAutoUpdate: false })
    if (still) { scene.add(o); continue }
    movers.add(o)
    tasks.push((i, j, u) => {
      if (!many) { between(places, 0, i, j, u, o.matrix); o.visible = o.matrix.elements[15] > 0; o.matrixWorldNeedsUpdate = true; return }
      for (let k = 0; k < p.copies; k++) o.setMatrixAt(k, between(places, k * film.frames * 16, i, j, u, M2)); o.instanceMatrix.needsUpdate = true
    })
    if (p.posAll) {
      const P = await numbers(p.posAll), N = await numbers(p.normalAll), n = P.length / film.frames, pos = g.attributes.position, nor = g.attributes.normal; pos.usage = nor.usage = T.DynamicDrawUsage
      tasks.push((i, j, u) => { const a = i * n, b = j * n, x = pos.array, y = nor.array; for (let k = 0; k < n; k++) { x[k] = P[a + k] + (P[b + k] - P[a + k]) * u; y[k] = N[a + k] + (N[b + k] - N[a + k]) * u } pos.needsUpdate = nor.needsUpdate = true })
    }
  }
  return { movers, pose: (i, j, u) => tasks.forEach(f => f(i, j, u)) }
}
const M2 = new T.Matrix4()
