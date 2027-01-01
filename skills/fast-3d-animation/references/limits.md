# What is different from Blender

## Not supported: the freeze stops, warns or leaves it out
| Thing | Instead |
|---|---|
| Hair strands, smoke, fire, fog volumes, Grease Pencil | hair as mesh cards; light dust or haze in `extra.js`; or render that shot in Blender |
| Fluids, or modifiers that change the number of points during the shot | render in Blender, or swap between fixed meshes |
| Orthographic or panoramic cameras | a far camera with a long lens |
| Materials or a world that change over time | the freeze warns and keeps the first frame. Animate a lamp instead, or use `extra.js` |
| Compositor effects | glow, exposure and tint in `look.json`, or ffmpeg afterwards |
| Python drivers and scripts inside a `.blend` | switched off for safety. Bake the movement to keyframes first |

## Looks different
| You see | Why | Fix |
|---|---|---|
| Mirrors and shiny floors do not show moving things | reflections come from one 360 degree photo taken in the middle of the action | rougher material, other angle, or Blender for that shot |
| Moving thing too bright or dark in a corner or under a roof | the same photo lights it everywhere | add a live lamp, or split the shot |
| Moving thing gets no light from a small lamp | only four lamps are live | `lamp["fast3d"] = "live"` |
| No colour from a moving thing on the floor beside it | light bounced off moving things is not worked out | usually invisible; a faint coloured lamp parented to it |
| Blotches in dark corners | too few samples | `--samples 512` |
| Blurry or blocky shadows of still things | stored light too small | `--light 4096`, or remove big things the camera never sees |
| Sun shadows stop at some distance | sun shadows cover the area around the focus point | raise `shadowReach` in `look.json` |
| Dotted highlights, or lens blur that looks like separate copies | too few passes for that much blur | `--passes 32`, or a higher f-stop |
| Skin and wax look hard | light inside materials is not worked out | keep skin further away, or a warm light from behind |
| Glass | simple bending only | fine at a distance |

The colour look (AgX, Filmic, Standard, exposure, gamma) is copied from the scene, so shots filmed here and shots rendered in Blender match.
