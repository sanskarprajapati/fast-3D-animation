"""One frame of the original scene in Cycles, to compare the fast picture with."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import bpy
import common

opt = common.options()
sc = common.open_scene(opt["source"])
common.use_chip(sc)
r = sc.render
sc.cycles.samples, sc.cycles.use_denoising = opt["samples"], True
r.resolution_percentage = int(r.resolution_percentage * opt["scale"])
r.image_settings.file_format, r.filepath = "PNG", opt["out"]
r.use_compositing = r.use_sequencer = False      # a scene may save files of its own from there; never write over them
took = []
for f in (opt["frame"], opt["frame"] + 1, opt["frame"]):    # the first one also loads everything, so it does not count
    sc.frame_set(f)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    took.append(time.time() - t)
print(f"[freeze] SECONDS {sum(took[1:]) / 2:.2f}", flush=True)
