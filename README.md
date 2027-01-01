# fast-3D-animation

A free skill that lets your AI agent make 3D animation videos and 3D scenes fast, on your own computer. You get a normal Blender scene and a finished MP4. No AI video generator is involved.

![A wooden toy train going round its track by a sunny window](docs/demo.webp)

This 10-second film was made with it. Every frame is 3D, built with code. The whole scene is in [`examples/toy-train`](skills/fast-3d-animation/examples/toy-train/build.py).

![Time for the demo film](docs/4_time.png)

## Why 3D is slow, and what we do about it

### How Blender makes a frame

![Blender follows rays of light around a room](docs/1_blender.png)

Think of a painter who paints the whole room again for every frame, even when only a toy train has moved. The result is beautiful. It also takes seconds or minutes per frame, and one second of video has 24 to 30 frames.

### How game engines make a frame

![A game engine turns triangles into colored dots](docs/2_game.png)

A game has to draw a new frame many times a second, so it can't follow light around the room. It uses shortcuts instead. Blender has an engine that works a lot like this too, called EEVEE.

### What we do

![Four real pictures: colors only, stored light, one quick picture, the average of sixteen](docs/3_ours.png)

Most of a scene stands still. The light on a wall is the same in frame 1 and frame 300, so there's no need to work it out 300 times.

1. **Freeze.** Blender follows the light around the room once and saves it as a picture. It also writes down where every moving thing is on every frame. This is the slow part, and it happens one time.
2. **Play.** A web browser shows the scene the way a game does, with Blender's saved light already on the walls. Only the moving things and the main lamps are worked out again.
3. **Record.** For each frame the browser takes 16 quick pictures, each from a slightly different moment and lens point, and averages them. That gives soft shadows, lens blur and motion blur.

It's like painting the stage once and then only moving the actors.

### Does it look the same?

![The same frame, Blender on the left and this skill on the right](docs/compare.jpg)

Left is Blender, right is this skill, same scene and same moment. They're close, not identical. Look at the reflections and the softest shadows to see the difference.

## Good for, and not good for

| Works well | Use normal Blender |
|---|---|
| Rooms, products, machines, toys, buildings, explainers | Smoke, fire, water, strands of hair |
| A moving camera in a set that stands still | Mirrors and very shiny floors |
| Characters with bones, cloth, things that fall and roll | Close-ups of skin or thick glass |
| Long shots: the longer the film, the more time you save | Very short shots, where the one-time step takes longer than you save |

## Install

**Claude Code, as a plugin**

```
/plugin marketplace add sanskarprajapati/fast-3D-animation
/plugin install fast-3d-animation@fast-3d-animation
```

**Claude Code, as a plain skill**

```bash
git clone https://github.com/sanskarprajapati/fast-3D-animation.git
mkdir -p ~/.claude/skills
cp -R fast-3D-animation/skills/fast-3d-animation ~/.claude/skills/
```

**Other agents** that can read files and run commands: tell them to read `skills/fast-3d-animation/SKILL.md` and follow it.

Then ask for something:

> Make a 10-second 3D video of an old clock opening up to show its gears turning.

> My file shop.blend takes 9 hours to render. Make it faster.

## What your computer needs

| Tool | Get it |
|---|---|
| macOS or Linux | Windows isn't supported yet |
| Blender 4.2 or newer | [blender.org](https://www.blender.org/download) |
| Google Chrome | [google.com/chrome](https://www.google.com/chrome) |
| Node 20.11 or newer | [nodejs.org](https://nodejs.org) |
| ffmpeg | `brew install ffmpeg` or `sudo apt install ffmpeg` |

So far it has only been tried on a Mac with an M4 chip and 16 GB of memory, with Blender 5.2. Linux and older Blender versions should work but are untested. If something breaks, please open an issue.

## Use it without an agent

```bash
cd skills/fast-3d-animation/engine
python3 fast3d.py setup
python3 fast3d.py new my_film          # a small starter scene
python3 fast3d.py freeze my_film       # the slow part, once
python3 fast3d.py record my_film       # my_film/out/film.mp4
python3 fast3d.py compare my_film 60   # one frame next to Blender, with both times
```

To use your own scene, run `python3 fast3d.py new my_film your.blend`. It works on a copy, and your file is never changed.

## Licence

[MIT](LICENSE). [three.js](https://threejs.org) is included under its own MIT licence.
