"""Copies a .blend into a film folder and keeps its pictures and linked files connected. The original is only read."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import bpy
import common

opt = common.options()
bpy.ops.wm.open_mainfile(filepath=opt["source"], use_scripts=False)
lost = common.missing_files()
if lost:
    common.log("WARNING already missing in the original:", ", ".join(lost[:12]))
bpy.ops.wm.save_as_mainfile(filepath=opt["out"], copy=True, relative_remap=True)
