# Building scenes that look real and freeze well

Contents: light, surfaces, movement, camera, settings on objects, browser extras, mistakes

## Light
- One strong main light from the side or behind, soft fill from everywhere else. Light from behind the camera flattens everything.
- The four strongest lamps stay live: their shadows follow moving things. All other lamps are stored in the set and do **not** light moving things directly. Keep the important ones in the first four, or set `lamp["fast3d"] = "live"` or `"baked"`.
- Lamps that change (flicker, move, switch on) must be live.
- Glowing materials light the set, not the moving things.
- Close rooms properly. A room with a missing wall or ceiling fills with sky light and looks washed out.
- Give suns a real size (`angle` about half a degree, 2 for soft) and lamps a real size. Point-sized lamps make hard, fake shadows.

## Surfaces
- Plain Principled values and ordinary image textures (with UV and a simple Mapping scale) are copied exactly and stay sharp at any size. Use these for big floors, walls and ground.
- Anything else (noise, colour ramps, mixes, bump) is painted into a picture per object, 4096 pixels at most. Good for objects; a large floor gets blurry near the camera. Split it, or use a repeating image.
- `object["fast3d_texture"] = 2048` sets the picture size yourself.
- Nothing real is one flat colour. Vary grain, roughness and large patches a little. Round every hard edge (Bevel, 2-4 segments): edges that catch light are half of realism.
- Real colours are duller than you think: wood .2-.5, soil .1-.2, leaves .05-.12, white paint .75. Avoid pure black and white.
- Every object needs something touching the ground and a shadow there, or it floats.

## Movement
- Anything Blender can move works, colours and materials excepted: keyframes, constraints, parents, drivers without Python, bones, shape keys, cloth, soft and rigid bodies, instances. Each frame is simply written down.
- Simulations: run them inside Blender first (or let the freeze play them from the first frame).
- Meshes must keep the same number of points during the shot.
- Weight sells it: slow to start, fast to fall, a dead stop, then small results such as a bounce or dust. Things that are alive never hold perfectly still.
- Wheels and feet must match the distance travelled: turn = distance / radius.
- Motion blur follows the scene's own setting. Switch it on.

## Camera
- Put an empty where the eye should look, aim with a Track To constraint, and use it as the focus object.
- Long, slow moves. Lens 35-50 mm for rooms and products. Blur grows with closeness; strong blur on a wide shot looks like a model railway.
- Cuts: bind cameras to timeline markers. They are followed exactly.

## Browser extras
For things that are easier live (dust, sparks, thousands of grass blades), set `"extra": true` in `look.json` and write `extra.js` in the film folder:
```js
export default async function ({ T, scene, film, patch, random }) {
  const r = random(1), n = 400, g = new T.BufferGeometry()
  const home = Float32Array.from({ length: n * 3 }, () => r() * 2 - 1)
  g.setAttribute('position', new T.BufferAttribute(home.slice(), 3))
  scene.add(new T.Points(g, new T.PointsMaterial({ size: .006, color: 0xffe0b0, transparent: true, opacity: .5 })))
  return { update(seconds) {
    const p = g.attributes.position
    for (let i = 0; i < n; i++) p.array[i * 3 + 1] = home[i * 3 + 1] + .05 * Math.sin(seconds * .6 + i)
    p.needsUpdate = true
  } }
}
```
`T` is three.js. Y is up: Blender's (x, y, z) is (x, z, -y) here. Put meshes through `patch(material)`. Everything must be worked out from `seconds` alone: frames are drawn many times and out of order, so never add to a value per frame and never use `Math.random` or `Date`.

`look.json` also takes `exposure`, `bloom` (glow, try .03), `vignette` (.2), `tint` ([r,g,b]), `shadowSize` (2048), `shadowReach` (metres around the focus that get sharp sun shadows) and `skyShadow` (0 turns off soft shadows under moving things). None of them needs a new freeze.

## Mistakes that cost time
- Testing one frame and filming the rest unseen. Use `sheet`.
- Moving objects by a hair in the "still" set, for example a leftover keyframe or a live driver: they are then treated as moving and get simpler light. The freeze prints how many things move; check that the number makes sense.
- Huge point counts. Nobody sees the eighth subdivision level.
