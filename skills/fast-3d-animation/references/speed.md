# Where the time goes

A Cycles frame spends its time on getting the scene ready, following light paths, and cleaning up the noise. Following light is usually the largest part, and it is repeated for every frame, although the light on a still wall is the same in all of them.

| | Blender, every frame | This skill |
|---|---|---|
| Light that bounces off the set | worked out again | once, saved in a picture |
| Direct light and shadows of the main lamps | many random rays | one shadow picture per pass |
| Complicated materials | run again for every ray | painted once |
| Lens blur, motion blur, soft shadows | more rays until the noise is gone | average of 16 passes, no noise to clean |
| Smoothing, bones, cloth | prepared again | saved once |

So the saving grows with the length of the film. Count both parts when you tell someone:
`total = freeze + frames x live time` against `frames x Blender time`. Get all three numbers from `freeze` and `compare`.

Averaging 16 passes needs no memory from one frame to the next, so nothing smears or flickers.

## When a shot has to stay in Blender
In this order, each measured on one typical frame before and after:
1. `render.use_persistent_data = True`: still things are not prepared again for every frame.
2. Fewer samples with the denoiser on (try 32-64), then look at thin lines, bubbles and smoke, which break first.
3. Save subdivision, cloth and bones to a cache (Alembic or PC2). Preparing smooth surfaces can cost more than the light.
4. Light bounces 4 instead of 12, caustics off.
5. Render in parts that can be continued: write PNG frames, never a movie file.
6. EEVEE for shots where its light is good enough.
