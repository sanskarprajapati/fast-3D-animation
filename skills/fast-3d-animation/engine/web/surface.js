// Materials, and the two tricks that make a live picture look like a slow one: stored light, and sky shadows under moving things.
import * as T from 'three'

// Area lamps are played as a wide spot that gets weaker towards the side, as a real flat lamp does. A negative soft edge marks them.
T.ShaderChunk.lights_pars_begin = T.ShaderChunk.lights_pars_begin.replace('return smoothstep( coneCosine, penumbraCosine, angleCosine );', 'if (penumbraCosine < coneCosine) return max(angleCosine, 0.0); return smoothstep( coneCosine, penumbraCosine, angleCosine );')

/** Depth seen from one point of the sky, only things that move. Shared by every material. */
export const SKY = { skyMap: { value: null }, skyMat: { value: new T.Matrix4() }, skyOn: { value: 0 }, skyStep: { value: 1 / 1024 }, skyBias: { value: .002 }, roomOn: { value: 0 }, roomLow: { value: new T.Vector3() }, roomHigh: { value: new T.Vector3() }, roomEye: { value: new T.Vector3() } }

// The surroundings are one photo taken from one spot. Inside a room, a reflection is first followed to the wall it hits, then looked up in the photo.
const ROOM_GLSL = `varying vec3 vPlace; uniform float roomOn; uniform vec3 roomLow, roomHigh, roomEye;
vec3 inRoom(vec3 d) { if (roomOn < .5) return d; vec3 p = clamp(vPlace, roomLow + .01, roomHigh - .01), s = max((roomHigh - p) / (d + sign(d) * 1e-5 + 1e-9), (roomLow - p) / (d + sign(d) * 1e-5 + 1e-9)); return normalize(p + d * min(s.x, min(s.y, s.z)) - roomEye); }
`
const REFLECT = T.ShaderChunk.envmap_physical_pars_fragment.replace('reflectVec = inverseTransformDirection( reflectVec, viewMatrix );', 'reflectVec = inRoom( inverseTransformDirection( reflectVec, viewMatrix ) );')
// Shadows are looked up slightly off the surface, on the side the camera sees, so a mesh with flipped faces does not shade itself.
const SHADOW = T.ShaderChunk.shadowmap_vertex.replace('vec4 shadowWorldPosition;', 'shadowWorldNormal *= dot( shadowWorldNormal, cameraPosition - worldPosition.xyz ) < 0. ? -1. : 1.; vec4 shadowWorldPosition;')
if (!REFLECT.includes('inRoom') || !SHADOW.includes('cameraPosition')) throw new Error('this three.js version is not the one this engine was written for')
const SKY_GLSL = `uniform sampler2D skyMap; uniform mat4 skyMat; uniform float skyOn, skyStep, skyBias;
float skyOpen() { if (skyOn < .5) return 1.; vec3 q = (skyMat * vec4(vPlace, 1.)).xyz; if (any(lessThan(q, vec3(0.))) || any(greaterThan(q, vec3(1.)))) return 1.;
  float s = 0.; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) s += step(q.z - skyBias, texture2D(skyMap, q.xy + vec2(x, y) * skyStep).r); return s / 9.; }
float lum(vec3 c) { return dot(c, vec3(.2126, .7152, .0722)); }
`
const STORED = `float open_ = skyOpen(); vec3 kept = texture2D(lightMap, vLightMapUv).rgb * lightMapIntensity * open_; irradiance += kept;
#if defined(USE_ENVMAP) && defined(RE_IndirectSpecular)
  float seen = min(1., lum(kept) / max(lum(getIBLIrradiance(geometryNormal)), 1e-4)); radiance += getIBLRadiance(geometryViewDir, geometryNormal, material.roughness) * seen;
  #ifdef USE_CLEARCOAT
    clearcoatRadiance += getIBLRadiance(geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness) * seen;
  #endif
#endif
`

/** Prepares any three.js material for this stage. Use it on materials made in extra.js too. */
export function patch(m) {
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, SKY)
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vPlace;').replace('#include <project_vertex>', `#include <project_vertex>
      { vec4 w_ = vec4(transformed, 1.);
      #ifdef USE_INSTANCING
        w_ = instanceMatrix * w_;
      #endif
      vPlace = (modelMatrix * w_).xyz; }`)
    s.vertexShader = s.vertexShader.replace('#include <shadowmap_vertex>', SHADOW)
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\n' + ROOM_GLSL).replace('#include <envmap_physical_pars_fragment>', REFLECT).replace('#include <lights_physical_pars_fragment>', '#include <lights_physical_pars_fragment>\n' + SKY_GLSL).replace('#include <lights_fragment_maps>', m.lightMap ? STORED : `#include <lights_fragment_maps>
      #if defined(USE_ENVMAP) && defined(RE_IndirectSpecular)
        { vec3 n_ = inverseTransformDirection(geometryNormal, viewMatrix); float o_ = mix(1., skyOpen(), clamp(n_.y * .7 + .6, 0., 1.)); iblIrradiance *= o_; radiance *= mix(1., o_, .6); }   // light from below comes from the floor, not the sky
      #endif`)
  }
  m.customProgramCacheKey = () => 'fast3d' + !!m.lightMap
  return m
}

const pictures = new Map(), loader = new T.TextureLoader()
async function picture([file, sx, sy], srgb) {
  const k = [file, sx, sy, srgb].join()
  if (!pictures.has(k)) pictures.set(k, loader.loadAsync('/film/' + file).then(t => Object.assign(t, { colorSpace: srgb ? T.SRGBColorSpace : T.NoColorSpace, wrapS: T.RepeatWrapping, wrapT: T.RepeatWrapping, anisotropy: 16, repeat: new T.Vector2(sx, sy) })))
  return pictures.get(k)
}

/** A plain description from scene.json -> a three.js material. */
export async function material(d, lightMap) {
  const rich = d.glass > .01 || d.coat > .01 || d.sheen > .01
  const m = new (rich ? T.MeshPhysicalMaterial : T.MeshStandardMaterial)({ color: new T.Color(...d.color), roughness: Math.max(.05, d.rough), metalness: d.metal, side: T.DoubleSide, shadowSide: T.DoubleSide })
  if (rich) Object.assign(m, { transmission: d.glass, ior: d.ior, thickness: d.glass > .01 ? .05 : 0, clearcoat: d.coat, clearcoatRoughness: Math.max(.09, d.coatRough), sheen: d.sheen })
  if (rich) m.specularIntensity = Math.min(1, d.spec * 2)
  const top = Math.max(...d.emit)
  if (top > 0) { m.emissive = new T.Color(...d.emit.map(x => x / top)); m.emissiveIntensity = top }
  for (const [k, to, srgb] of [['map', 'map', true], ['roughMap', 'roughnessMap'], ['metalMap', 'metalnessMap'], ['normalMap', 'normalMap'], ['emitMap', 'emissiveMap', true]]) if (d[k]) m[to] = await picture(d[k], srgb)
  if (d.normalMap) m.normalScale.setScalar(d.normalScale)
  if (d.cut) m.alphaTest = .5
  else if (d.alpha < .99) Object.assign(m, { transparent: true, opacity: d.alpha, depthWrite: false })
  if (lightMap) { m.lightMap = lightMap; m.lightMapIntensity = Math.PI }
  return patch(m)
}
