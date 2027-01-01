#!/usr/bin/env python3
"""fast-3D-animation: make the light once in Blender, play the film live, record it.

  fast3d.py setup                                   installs the browser driver, says what is missing
  fast3d.py new     FOLDER [their.blend]            a film folder with a small starter scene, or with a copy of their scene
  fast3d.py freeze  FOLDER [--light 2048] [--samples 256] [--from 1 --to 250]
                                                    FOLDER/scene.blend or FOLDER/build.py -> FOLDER/data (the slow part, once)
  fast3d.py still   FOLDER 0,60,120 [--passes 16] [--show colors|stored]
                                                    test pictures (film frames count from 0)
  fast3d.py sheet   FOLDER 0 120 10                 one picture with every 10th frame
  fast3d.py compare FOLDER 60 [--samples 128]       the same frame in Blender and live, side by side, with both times
  fast3d.py record  FOLDER [out.mp4] [--passes 16] [--scale 1] [--from 0 --to 300] [--audio sound.wav]
  fast3d.py check   FOLDER [out.mp4]                length, frozen parts, black frames, sudden changes
"""
import argparse, fcntl, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.environ.get("FAST3D_TOOLS") or os.path.expanduser("~/.cache/fast-3d-animation")
LOOK = {"exposure": 1, "bloom": 0, "vignette": 0, "extra": False}


def stop(text):
    raise SystemExit(f"fast3d: {text}")


def blender():
    found = os.environ.get("BLENDER") or shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    return found if os.path.exists(found) else stop("Blender not found. Install it from blender.org, or set BLENDER=/path/to/blender")


class Turn:
    """Only one heavy job at a time, so the computer never runs out of memory."""

    def __enter__(self):
        os.makedirs(TOOLS, exist_ok=True)
        self.f, t = open(os.path.join(TOOLS, "lock"), "w"), time.time()
        fcntl.flock(self.f, fcntl.LOCK_EX)
        if time.time() - t > 2:
            print(f"waited {time.time() - t:.0f}s for another job")

    def __exit__(self, *_):
        self.f.close()


def run_blender(script, opt):
    cmd = [blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", os.path.join(HERE, "blender", script), "--", json.dumps(opt)]
    lines = []
    with Turn():
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            lines.append(line)
            if line.startswith("[freeze]"):
                print(line[9:], end="", flush=True)
        if p.wait():
            stop("Blender stopped:\n" + "".join(l for l in lines if not l.startswith("[freeze]"))[-2500:])
    return "".join(lines)


def play(**opt):
    with Turn():
        p = subprocess.Popen(["node", os.path.join(HERE, "film.mjs"), json.dumps({**opt, "tools": TOOLS})], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        last = ""
        for line in p.stdout:
            last = line.strip() or last
            if not line.startswith("{"):
                print(line.strip(), flush=True)
        if p.wait():
            stop("recording failed: " + last)
    return last


def source(folder):
    for name in ("scene.blend", "build.py"):
        if os.path.exists(os.path.join(folder, name)):
            return os.path.join(folder, name)
    stop(f"put scene.blend or build.py in {folder}")


def scene(folder):
    p = os.path.join(folder, "data", "scene.json")
    if not os.path.exists(p):
        stop("run `freeze` first")
    with open(p) as f:
        return json.load(f)


def setup(_):
    missing = []
    for tool, link in (("node", "nodejs.org (version 20.11 or newer)"), ("npm", "nodejs.org"), ("ffmpeg", "ffmpeg.org, or: brew install ffmpeg")):
        if not shutil.which(tool):
            missing.append(f"{tool}: {link}")
    chrome = os.environ.get("CHROME") or next((c for c in ("/Applications/Google Chrome.app", shutil.which("google-chrome"), shutil.which("google-chrome-stable")) if c and os.path.exists(c)), None)
    if not chrome:
        missing.append("Google Chrome: google.com/chrome (or set CHROME=/path/to/chrome)")
    if missing:
        stop("please install first:\n  " + "\n  ".join(missing))
    os.makedirs(TOOLS, exist_ok=True)
    if not os.path.exists(os.path.join(TOOLS, "node_modules", "playwright-core")):
        subprocess.run(["npm", "install", "--prefix", TOOLS, "--no-audit", "--no-fund", "--silent", "playwright-core@^1.50.0"], check=True)
    version = subprocess.run([blender(), "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    print("ready:", version, "|", chrome)


def new(a):
    if os.path.exists(os.path.join(a.folder, "build.py")):
        stop("this folder already has a build.py")
    os.makedirs(a.folder, exist_ok=True)
    write_look(a.folder)
    if a.what:
        scene_file = os.path.join(a.folder, "scene.blend")
        if os.path.exists(scene_file):
            stop("this folder already has a scene.blend")
        run_blender("bring.py", {"source": os.path.abspath(a.what[0]), "out": scene_file})
        return print("copied to", scene_file, "- the original is untouched. Now run freeze")
    shutil.copy(os.path.join(HERE, "starter.py"), os.path.join(a.folder, "build.py"))
    print("edit", os.path.join(a.folder, "build.py"), "then run freeze")


def write_look(folder):
    p = os.path.join(folder, "look.json")
    if not os.path.exists(p):
        with open(p, "w") as f:
            json.dump(LOOK, f, indent=1)


def freeze(a):
    src, data, t = source(a.folder), os.path.join(a.folder, "data"), time.time()
    write_look(a.folder)
    os.makedirs(data, exist_ok=True)
    for f in os.listdir(data):       # only files this tool writes
        if re.fullmatch(r"scene(_\d+\.bin|\.json)|tex_\d+\.png|(light|around|sky|look)\.bin", f):
            os.remove(os.path.join(data, f))
    run_blender("freeze.py", {"source": src, "out": data, "light": a.light, "samples": a.samples or 256, "from": a.start, "to": a.end})
    print(f"frozen in {time.time() - t:.0f}s. This is done once; moving the camera or things again needs a new freeze.")


def still(a):
    os.makedirs(os.path.join(a.folder, "out"), exist_ok=True)
    play(film=a.folder, mode="still", frames=[int(x) for x in a.what[0].split(",")], out=os.path.join(a.folder, "out", (a.show or "still") + "_{frame}.png"), passes=a.passes, scale=a.scale, show=a.show or "")


def sheet(a):
    first, last, step = map(int, a.what)
    frames, out = list(range(first, last, step)), os.path.join(a.folder, "out")
    os.makedirs(out, exist_ok=True)
    play(film=a.folder, mode="still", frames=frames, out=os.path.join(out, ".cell_{frame}.png"), passes=min(a.passes, 8), scale=.35)
    cells = [os.path.join(out, f".cell_{f:04d}.png") for f in frames]
    cols = min(len(cells), 5)
    args = [x for c in cells for x in ("-i", c)]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", "".join(f"[{i}]" for i in range(len(cells))) + f"concat=n={len(cells)}:v=1,scale=480:-2,tile={cols}x{-(-len(cells) // cols)}:padding=4", "-frames:v", "1", os.path.join(out, "sheet.png")], check=True)
    for c in cells:
        os.remove(c)
    print(os.path.join(out, "sheet.png"))


def compare(a):
    s, f, out = scene(a.folder), int(a.what[0]), os.path.join(a.folder, "out")
    os.makedirs(out, exist_ok=True)
    slow, fast = os.path.join(out, f"blender_{f:04d}.png"), os.path.join(out, f"still_{f:04d}.png")
    text = run_blender("truth.py", {"source": source(a.folder), "out": slow, "frame": s["first"] + f, "samples": a.samples or 128, "scale": a.scale})
    play(film=a.folder, mode="still", frames=[f], out=os.path.join(out, "still_{frame}.png"), passes=a.passes, scale=a.scale)
    ms = json.loads(play(film=a.folder, mode="speed", frames=[f], out=out, passes=a.passes, scale=a.scale))["ms"]
    both = os.path.join(out, f"compare_{f:04d}.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", slow, "-i", fast, "-filter_complex", "hstack", both], check=True)
    seconds = float(re.search(r"SECONDS ([\d.]+)", text)[1])
    print(f"{both}  (left Blender, right live)\nBlender {seconds:.2f} s a frame, live {ms / 1000:.2f} s a frame: {seconds * 1000 / ms:.0f} times faster, not counting the one-time freeze")


def record(a):
    s, out = scene(a.folder), a.what[0] if a.what else os.path.join(a.folder, "out", "film.mp4")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    start, end = a.start or 0, min(a.end or s["frames"], s["frames"])
    silent = out if not a.audio else out[:-4] + "_silent.mp4"
    r = json.loads(play(film=a.folder, mode="record", out=os.path.abspath(silent), passes=a.passes, scale=a.scale, fps=s["fps"], **{"from": start, "to": end}))
    if a.audio:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", a.audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-t", f"{(end - start) / s['fps']:.3f}", "-movflags", "+faststart", out], check=True)
        os.remove(silent)
    print(f"{out}: {r['frames']} frames in {r['seconds']} s ({r['seconds'] / r['frames']:.2f} s a frame)")


def check(a):
    s, file = scene(a.folder), a.what[0] if a.what else os.path.join(a.folder, "out", "film.mp4")
    w, h = 160, 90
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", file, "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    frames = [raw[i:i + w * h] for i in range(0, len(raw), w * h)]
    light = [sum(f[::7]) / len(f[::7]) for f in frames]
    change = [sum(abs(x - y) for x, y in zip(p[::5], q[::5])) / len(p[::5]) for p, q in zip(frames, frames[1:])]
    sudden = [i + 1 for i, c in enumerate(change) if c > 8 and c > 3 * (sorted(change[max(0, i - 6):i + 7])[len(change[max(0, i - 6):i + 7]) // 2] + 1)]
    cuts = [i for i in range(1, s["frames"]) if s["cameras"][i]["id"] != s["cameras"][i - 1]["id"]]
    print(f"{len(frames)} frames (the scene has {s['frames']}), {len(frames) / s['fps']:.2f} s, mean brightness {sum(light) / len(light):.0f} of 255")
    print("black frames:", [i for i, x in enumerate(light) if x < 2] or "none")
    print("sudden changes, look at each one:", [i for i in sudden if i not in cuts] or "none", "| camera cuts:", cuts or "none")
    print("frames that do not change at all:", sum(c == 0 for c in change))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = dict(setup=setup, new=new, freeze=freeze, still=still, sheet=sheet, compare=compare, record=record, check=check)
    p.add_argument("job", choices=jobs)
    p.add_argument("folder", nargs="?")
    p.add_argument("what", nargs="*")
    p.add_argument("--passes", type=int, default=16)
    p.add_argument("--scale", type=float, default=1)
    p.add_argument("--light", type=int, default=2048)
    p.add_argument("--samples", type=int)
    p.add_argument("--from", dest="start", type=int)
    p.add_argument("--to", dest="end", type=int)
    p.add_argument("--audio")
    p.add_argument("--show", choices=["colors", "stored"], help="with still: one layer on its own, to find faults")
    a = p.parse_args()
    if a.job != "setup" and not a.folder:
        stop("say which film folder")
    need = dict(still=1, sheet=3, compare=1).get(a.job, 0)
    if len(a.what) < need:
        stop(f"`{a.job}` needs {need} more value(s), see: fast3d.py --help")
    if a.folder:
        a.folder = os.path.abspath(a.folder)
    jobs[a.job](a)


if __name__ == "__main__":
    main()
