"""Shared pieces: opening the scene, the graphics chip, and the numbers file the browser reads."""
import json, os, sys
import bpy
import numpy as np

YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], np.float32)  # Blender is Z up, the browser is Y up
SOLID = {"MESH", "CURVE", "FONT", "SURFACE", "META"}


def log(*a):
    print("[freeze]", *a, flush=True)


def options():
    """Everything after `--` is one JSON object written by fast3d.py."""
    return json.loads(sys.argv[sys.argv.index("--") + 1])


def new_material(name):
    m = bpy.data.materials.new(name)
    if not m.node_tree:          # always there from Blender 5, not before
        m.use_nodes = True
    return m


def missing_files():
    """Pictures and linked files the scene asks for that are not on the disk."""
    def gone(x, packed=None):
        return not packed and x.filepath and not os.path.exists(bpy.path.abspath(x.filepath, library=x.library))
    return [l.name for l in bpy.data.libraries if gone(l, l.packed_file)] + [i.name for i in bpy.data.images if i.source == "FILE" and i.users and not i.has_data and gone(i, i.packed_file)]


def warn_about(sc):
    """Says out loud what will not look the same."""
    moves = lambda x: x and x.animation_data and (x.animation_data.action or x.animation_data.drivers)
    for m in bpy.data.materials:
        if m.users and (moves(m) or moves(m.node_tree)):
            log(f"WARNING material {m.name} changes over time; it stays as it is on the first frame")
    if sc.world and (moves(sc.world) or moves(sc.world.node_tree)):
        log("WARNING the world changes over time; it stays as it is on the first frame")
    if getattr(sc, "compositing_node_group", None) or (bpy.app.version < (5, 0, 0) and sc.use_nodes):
        log("WARNING compositor effects are left out")


def open_scene(source):
    """Opens a .blend, or runs a build script that makes the scene."""
    if source.endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=source, use_scripts=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sys.path.insert(0, os.path.dirname(source))
        with open(source) as f:
            exec(compile(f.read(), source, "exec"), {"__name__": "__main__", "__file__": source})
    sc = bpy.context.scene
    if not sc.camera:
        raise SystemExit("This scene has no active camera. Add one and run again.")
    if sc.camera.data.type != "PERSP":
        raise SystemExit("Only perspective cameras are supported.")
    lost = missing_files()
    if lost:
        raise SystemExit("These files of the scene are missing: " + ", ".join(lost[:12]) + ". Bring the scene in with `fast3d.py new FOLDER file.blend`, which keeps its pictures connected.")
    for m in bpy.data.materials:
        if not m.node_tree and not m.is_grease_pencil:
            color, rough, metal = list(m.diffuse_color), m.roughness, m.metallic
            m.use_nodes = True
            s = m.node_tree.nodes["Principled BSDF"].inputs
            s["Base Color"].default_value, s["Roughness"].default_value, s["Metallic"].default_value = color, rough, metal
    return sc


def use_chip(sc):
    """Cycles on the graphics chip if there is one."""
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            return kind
    return "CPU"


def match_viewport(sc):
    """Background evaluation uses viewport settings, so make them equal to the render settings."""
    def walk(layer):
        for c in layer.children:
            if c.collection.hide_render:
                c.exclude = True
            if not c.exclude:
                c.hide_viewport = c.collection.hide_viewport = False
                walk(c)
    walk(bpy.context.view_layer.layer_collection)
    for ob in bpy.context.view_layer.objects:
        ob.hide_set(False)
        animated = ob.animation_data and ob.animation_data.action and "hide_render" in curve_paths(ob.animation_data.action)
        ob.hide_viewport = ob.hide_render and not animated
        for m in ob.modifiers:
            m.show_viewport = m.show_render
            if m.type in {"SUBSURF", "MULTIRES"}:
                m.levels = m.render_levels


def curve_paths(action):
    """Names of everything an action moves (layered actions in Blender 4.4+, plain ones before)."""
    if getattr(action, "layers", None):
        bags = [b for la in action.layers for st in la.strips for b in st.channelbags]
        return {c.data_path for b in bags for c in b.fcurves}
    return {c.data_path for c in getattr(action, "fcurves", [])}


class Store:
    """Writes arrays into .bin files and remembers where each one is."""
    LIMIT = 400_000_000

    def __init__(self, folder):
        self.folder, self.count, self.file, self.size = folder, 0, None, 0

    def add(self, array):
        a = np.ascontiguousarray(array)
        if self.file is None or self.size > self.LIMIT:
            self.close()
            self.name, self.count, self.size = f"scene_{self.count}.bin", self.count + 1, 0
            self.file = open(os.path.join(self.folder, self.name), "wb")
        pad = -self.size % 8
        self.file.write(b"\0" * pad)
        at = self.size + pad
        self.file.write(a.tobytes())
        self.size = at + a.nbytes
        return {"f": self.name, "o": at, "n": int(a.size), "t": a.dtype.name}

    def close(self):
        if self.file:
            self.file.close()


def pixels(image):
    a = np.empty(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(a)
    return a.reshape(image.size[1], image.size[0], 4)
