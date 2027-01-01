// Live lamps. Every pass takes one point of the lamp's surface, so the average of all passes has true soft shadows.
import * as T from 'three'
const UP = new T.Vector3(0, 1, 0), X = new T.Vector3(), Y = new T.Vector3(), D = new T.Vector3(), P = new T.Vector3(), M = new T.Matrix4()

export function lamps(film, scene, size) {
  const list = film.lamps.map(d => {
    const l = d.type === 'SUN' ? new T.DirectionalLight() : d.type === 'POINT' ? new T.PointLight() : new T.SpotLight()
    l.castShadow = true; l.shadow.mapSize.setScalar(d.type === 'POINT' ? size / 2 : size); l.shadow.radius = 1.5; l.shadow.autoUpdate = true; if (l.isSpotLight || l.isPointLight) l.decay = 2; scene.add(l); if (l.target) scene.add(l.target); return { d, l }
  })
  const box = new T.Box3(new T.Vector3(...film.box[0]), new T.Vector3(...film.box[1])), ball = box.getBoundingSphere(new T.Sphere())
  /** i,j,u: frames around this moment. a,b: this pass's spot on the lamp, 0..1. near: what the camera looks at. */
  return function set(i, j, u, a, b, near) {
    for (const { d, l } of list) {
      const k0 = d.keys[Math.min(i, d.keys.length - 1)], k1 = d.keys[Math.min(j, d.keys.length - 1)], mix = (x, y) => x + (y - x) * u; l.visible = true
      M.fromArray(k0.m.map((x, n) => mix(x, k1.m[n]))); P.setFromMatrixPosition(M); X.setFromMatrixColumn(M, 0).normalize(); Y.setFromMatrixColumn(M, 1).normalize(); D.setFromMatrixColumn(M, 2).normalize().negate()
      const c = k0.color.map((x, n) => mix(x, k1.color[n]) * (k0.on ? 1 : 0)), r = Math.sqrt(a), t = b * 6.28318, disc = s => P.addScaledVector(X, s * r * Math.cos(t)).addScaledVector(Y, s * r * Math.sin(t)), S = l.shadow
      l.color.setRGB(...c)
      if (l.isDirectionalLight) {
        const w = Math.tan(k0.angle / 2); D.addScaledVector(X, w * r * Math.cos(t)).addScaledVector(Y, w * r * Math.sin(t)).normalize()
        const reach = Math.min(ball.radius, near.radius), mid = near.radius < ball.radius ? near.at : ball.center, deep = ball.radius + mid.distanceTo(ball.center) + .1
        l.target.position.copy(mid); l.position.copy(mid).addScaledVector(D, -deep); l.intensity = 1
        Object.assign(S.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0, far: deep * 2 }); S.camera.updateProjectionMatrix(); S.bias = -(reach / size) * 3 / deep; S.normalBias = reach / size * 5
      } else {
        if (d.type === 'AREA') { const m = k0; m.size[0] && P.addScaledVector(X, (a - .5) * m.size[0] * X0(M, 0)).addScaledVector(Y, (b - .5) * m.size[1] * X0(M, 1)) } else disc(k0.radius)
        l.position.copy(P); l.intensity = d.type === 'AREA' ? 1 / Math.PI : 1 / (4 * Math.PI); const far = P.distanceTo(ball.center) + ball.radius + 1; l.distance = 0
        if (l.isSpotLight) { l.target.position.copy(P).add(D); l.angle = d.type === 'AREA' ? 1.33 : k0.cone / 2; l.penumbra = d.type === 'AREA' ? -.1 : Math.max(.001, k0.blend) }
        S.camera.near = Math.max(.02, far / 2000); S.camera.far = far; S.camera.updateProjectionMatrix(); const dot = 2 * P.distanceTo(near.at) * (l.isSpotLight ? Math.tan(l.angle) : 1) / S.mapSize.x; S.bias = -.0002; S.normalBias = Math.min(.06, Math.max(.002, dot * 1.6))
      }
      l.updateMatrixWorld(); l.target?.updateMatrixWorld()
    }
  }
}
const X0 = (m, k) => Math.hypot(...m.elements.slice(k * 4, k * 4 + 3))
export { UP }
