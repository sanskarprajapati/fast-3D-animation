---
name: fast-3d-animation
description: Makes 3D animation videos and 3D scenes fast. Blender works out the slow light one time, then the scene plays live in a browser like a game and is recorded frame by frame, so a shot that takes hours in Blender is recorded in minutes, on the user's own computer, with no AI video generator. Use it whenever someone wants a 3D animation, 3D scene, product shot, explainer, room or building fly-through, logo or character shot made with code or Blender; has a .blend file that renders too slowly; or says things like "Blender takes forever", "speed up my render", "render this animation faster" or "make me a 3D video of ...", even if they never say "fast". Not for flat 2D motion graphics, editing filmed footage, 3D printing files or interactive 3D websites.
---

# fast-3D-animation

Blender works out how light bounces again for every frame, even when almost nothing moved. This skill does it once:

1. **Build** a normal Blender scene with a camera and movement (or take the user's `.blend`).
2. **Freeze** it: Blender works out the light on everything that stands still and saves it as a picture, paints complicated materials into pictures, and writes down where every moving thing is on every frame. Slow, but one time.
3. **Film** it: a hidden Chrome plays the scene with the graphics chip and records each frame as the average of 16 quick pictures. That gives soft shadows, lens blur and motion blur.

Changing the picture size, number of passes, exposure, glow or sound needs no new freeze. Moving the camera or anything else does.

`ENGINE` below is the `engine` folder next to this file. Every command: `python3 ENGINE/fast3d.py --help`.

## First decide whether this is the right way

| The shot | What to do |
|---|---|
| A set that mostly stands still, with a moving camera, things, machines or characters | This skill. This is where the gain is biggest |
| Everything moves, or under about 50 frames | Plain Blender may be just as quick. Say so |
| Smoke, fluid, hair made of strands, glass that bends what is behind it in close-up, mirrors | Render that shot in Blender, or change the shot. See `references/limits.md` |

Mixing is fine: nine shots here and one in Blender, with the same colour look.

## Steps

### 1. Set up
```bash
python3 ENGINE/fast3d.py setup
```
Needs Blender 4.2 or newer, Google Chrome, Node 20.11+ and ffmpeg, on macOS or Linux. It installs one small browser driver in `~/.cache/fast-3d-animation` and says what is missing. Ask before installing anything else.

### 2. Build the scene
```bash
python3 ENGINE/fast3d.py new my_film       # my_film/build.py, a small scene that works
```
Write the scene as ordinary Blender Python in `build.py`. If the user has a file, run `fast3d.py new my_film their.blend`: it makes a copy that keeps its pictures connected and never touches the original. Agree on the length, shape (16:9 or 9:16) and what happens before building anything big.

`references/building.md` has what makes it look real and what freezes well. Read it before the first scene. `examples/toy-train/build.py` is a complete ten-second scene to learn from: wood grain, a train on a track, moving cloth, a sunny room.

### 3. Freeze small, look, then freeze for real
```bash
python3 ENGINE/fast3d.py freeze my_film --light 1024 --samples 64     # quick
python3 ENGINE/fast3d.py still my_film 0,60,120
python3 ENGINE/fast3d.py sheet my_film 0 240 20
```
Open every picture with your image reader. Code that runs is not a picture that works. Read every `WARNING` line from the freeze; each one names something that will look different. Fix the scene and repeat until the pictures are right, then freeze once at the normal size (leave out `--light` and `--samples`).

Long jobs: run them in the background. Only one heavy job runs at a time; the others wait by themselves.

### 4. Compare with Blender once
```bash
python3 ENGINE/fast3d.py compare my_film 60
```
The same frame, Blender on the left and live on the right, with both times. Use it to find what is off (`references/limits.md` lists causes) and to tell the user the **measured** speed. Never promise a number you did not measure, and always mention the freeze time beside it.

### 5. Film and check
```bash
python3 ENGINE/fast3d.py record my_film --audio sound.wav      # my_film/out/film.mp4
python3 ENGINE/fast3d.py check my_film
```
Look at every frame `check` names. Tell the user what you could not check yourself: how the movement feels and how the sound is.

## When it is still slow

- **The freeze is slow:** lower `--light` and `--samples` while trying things out; big objects with node materials are the main cost, so use plain colours or image textures on them.
- **Filming is slow:** `--passes 8` for drafts, `--scale .5` for a rough version, fewer lamps, fewer points in moving cloth and characters.
- **Many shots:** one folder per shot. Shots that share a set can share a `build.py` that reads the shot number.

`references/speed.md` explains where the time goes and how to speed up scenes that must stay in Blender.

## Where things are

| | |
|---|---|
| `references/building.md` | building scenes that look real and freeze well, moving things, extra effects in the browser |
| `references/limits.md` | what is not supported, what looks different, how to fix it |
| `references/speed.md` | where the time goes, and speeding up plain Blender |
| `examples/toy-train/` | a complete scene |
