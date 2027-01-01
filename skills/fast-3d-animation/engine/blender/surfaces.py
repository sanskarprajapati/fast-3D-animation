"""Materials. Simple ones are copied as numbers and pictures; node setups the browser cannot run are painted into pictures once."""
import math, os
import bpy
import numpy as np
from common import log, new_material, pixels

PLAIN = dict(color=[.8, .8, .8], rough=.5, metal=0., alpha=1., emit=[0., 0., 0.], glass=0., ior=1.45, coat=0., coatRough=.03, sheen=0., spec=.5)


def shader_of(mat):
    """The shader node plugged into the material output."""
    if not mat or not mat.node_tree:
        return None
    out = mat.node_tree.get_output_node("CYCLES") or mat.node_tree.get_output_node("ALL")
    return out.inputs["Surface"].links[0].from_node if out and out.inputs["Surface"].links else None


def picture(socket):
    """(image, [repeat x, repeat y]) when a socket is fed by a plain image, else None."""
    n = socket.links[0].from_node
    if n.type != "TEX_IMAGE" or not n.image or n.image.source not in {"FILE", "GENERATED"} or n.projection != "FLAT" or socket.links[0].from_socket.name != "Color":
        return None
    scale, v = [1., 1.], n.inputs["Vector"]
    if v.links and v.links[0].from_node.type == "MAPPING":
        m = v.links[0].from_node
        if any(m.inputs[k].links for k in ("Location", "Rotation", "Scale") if k in m.inputs) or any(m.inputs["Rotation"].default_value) or any(m.inputs["Location"].default_value):
            return None
        scale, v = list(m.inputs["Scale"].default_value)[:2], m.inputs["Vector"]
    if v.links:
        s = v.links[0]
        if not (s.from_node.type == "TEX_COORD" and s.from_socket.name == "UV") and not (s.from_node.type == "UVMAP" and s.from_node.uv_map in ("", "Surf")):
            return None
    return n.image, scale


def simple(mat):
    """The material as plain values, or None when it has to be painted into pictures."""
    s = shader_of(mat)
    d = dict(PLAIN)
    if s is None:
        return d
    val = lambda k: s.inputs[k].default_value
    if s.type == "EMISSION" and not any(i.links for i in s.inputs):
        return {**d, "color": [0, 0, 0], "spec": 0., "emit": [c * val("Strength") for c in val("Color")[:3]]}
    if s.type == "BSDF_GLASS" and not any(i.links for i in s.inputs):
        return {**d, "color": list(val("Color"))[:3], "rough": val("Roughness"), "ior": val("IOR"), "glass": 1.}
    if s.type != "BSDF_PRINCIPLED":
        return None
    d.update(color=list(val("Base Color"))[:3], rough=val("Roughness"), metal=val("Metallic"), alpha=val("Alpha"), glass=val("Transmission Weight"), ior=val("IOR"),
             coat=val("Coat Weight"), coatRough=val("Coat Roughness"), sheen=val("Sheen Weight"), spec=val("Specular IOR Level"), emit=[c * val("Emission Strength") for c in val("Emission Color")[:3]])
    for sock in s.inputs:
        if not sock.links:
            continue
        if sock.name == "Normal":
            n = sock.links[0].from_node
            got = picture(n.inputs["Color"]) if n.type == "NORMAL_MAP" and n.inputs["Color"].links and not n.inputs["Strength"].links else None
            if not got:
                return None
            d["normalMap"], d["normalScale"] = got, n.inputs["Strength"].default_value
        elif sock.name in ("Base Color", "Roughness", "Metallic"):
            got = picture(sock)
            if not got:
                return None
            d[{"Base Color": "map", "Roughness": "roughMap", "Metallic": "metalMap"}[sock.name]] = got
            d[{"Base Color": "color", "Roughness": "rough", "Metallic": "metal"}[sock.name]] = [1, 1, 1] if sock.name == "Base Color" else 1.
        else:
            return None
    return d


class Painter:
    """Paints node materials into pictures, one set per object."""

    def __init__(self, sc, folder):
        self.sc, self.folder, self.files, self.done = sc, folder, {}, {}

    def keep(self, image):
        """Copies an image file into the film folder once."""
        if image.name not in self.files:
            name = f"tex_{len(self.files)}.png"
            len(image.pixels)                  # makes Blender load it
            image.file_format = "PNG"
            image.save(filepath=os.path.join(self.folder, name), save_copy=True)      # a new file; the original picture stays as it is
            self.files[image.name] = name
        return self.files[image.name]

    def write(self, array, srgb):
        name = f"tex_{len(self.files)}.png"
        h, w = array.shape[:2]
        im = bpy.data.images.new(name, w, h, alpha=True)
        im.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
        a = array.copy()
        if srgb:
            x = np.clip(a[..., :3], 0, 1)
            a[..., :3] = np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
        im.pixels.foreach_set(a.astype(np.float32).ravel())
        im.filepath_raw, im.file_format = os.path.join(self.folder, name), "PNG"
        im.save()
        bpy.data.images.remove(im)
        self.files[name] = name
        return name

    def bake(self, ob, kind, size, feed=None):
        """Bakes one value of every material on `ob` into a fresh picture. feed(nodes, shader) returns the socket or value to read."""
        im = bpy.data.images.new("fast3d_bake", size, size, float_buffer=True)
        im.colorspace_settings.name = "Non-Color"
        undo = []
        for m in {s.material for s in ob.material_slots}:
            nt = m.node_tree
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image, nt.nodes.active = im, t
            undo.append((nt, t))
            if feed:
                out, e = nt.get_output_node("CYCLES") or nt.get_output_node("ALL"), nt.nodes.new("ShaderNodeEmission")
                undo.append((nt, e))
                src = feed(nt, shader_of(m), undo)
                if isinstance(src, bpy.types.NodeSocket):
                    nt.links.new(src, e.inputs["Color"])
                else:
                    e.inputs["Color"].default_value = (*src, 1)
                old = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
                nt.links.new(e.outputs[0], out.inputs["Surface"])
                undo.append((nt, (old, out.inputs["Surface"])))
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        self.sc.cycles.samples, self.sc.cycles.use_denoising = 3, False
        bpy.ops.object.bake(type=kind, margin=max(4, size // 128), use_clear=True, target="IMAGE_TEXTURES")
        a = pixels(im)
        for nt, x in reversed(undo):
            if isinstance(x, tuple):
                if x[0]:
                    nt.links.new(*x)
            else:
                nt.nodes.remove(x)
        bpy.data.images.remove(im)
        return a

    def paint(self, ob, size):
        """Turns all materials of `ob` into one plain material that uses pictures."""
        unwrap(ob, "Paint", size)      # a second layout: the pictures already on the object still need the first one
        nodes = [shader_of(s.material) for s in ob.material_slots]
        odd = {n.type for n in nodes if n and n.type != "BSDF_PRINCIPLED"}
        if odd:
            log(f"WARNING {ob.name}: shader {', '.join(sorted(odd))} is approximated by its colour, roughness and glow")
        has = lambda s, k: s and s.type == "BSDF_PRINCIPLED"
        read = lambda key, scalar: (lambda nt, s, undo: (s.inputs[key].links[0].from_socket if s.inputs[key].links else ([s.inputs[key].default_value] * 3 if scalar else list(s.inputs[key].default_value)[:3])) if has(s, key) else [0.] * 3)
        d = dict(PLAIN)
        if odd:
            color, rough = self.bake_pass(ob, size), self.bake(ob, "ROUGHNESS", size)
        else:
            color, rough = self.bake(ob, "EMIT", size, read("Base Color", False)), self.bake(ob, "EMIT", size, read("Roughness", True))
        linked = lambda k: any(has(n, k) and n.inputs[k].links for n in nodes)
        differs = lambda k: len({n.inputs[k].default_value if has(n, k) else 0. for n in nodes}) > 1
        first = next((n for n in nodes if n and n.type == "BSDF_PRINCIPLED"), None)
        orm = np.ones_like(color)
        orm[..., 1], orm[..., 2] = rough[..., 1], 0
        if first:
            g = lambda k: first.inputs[k].default_value
            d.update(ior=g("IOR"), glass=g("Transmission Weight"), coat=g("Coat Weight"), coatRough=g("Coat Roughness"), sheen=g("Sheen Weight"), spec=g("Specular IOR Level"))
            orm[..., 2] = self.bake(ob, "EMIT", size, read("Metallic", True))[..., 0] if linked("Metallic") or differs("Metallic") else g("Metallic")
            if linked("Alpha") or differs("Alpha"):
                color[..., 3] = self.bake(ob, "EMIT", size, read("Alpha", True))[..., 0]
                d["cut"] = True
            else:
                d["alpha"] = g("Alpha")
        d.update(color=[1, 1, 1], rough=1., metal=1., map=(self.write(color, True), [1, 1]))
        d["roughMap"] = d["metalMap"] = (self.write(orm, False), [1, 1])
        glow = self.bake(ob, "EMIT", size) if any(n and (n.type != "BSDF_PRINCIPLED" or n.inputs["Emission Strength"].links or n.inputs["Emission Strength"].default_value > 0) for n in nodes) else np.zeros(4)
        if glow.max() > 1e-4 and glow[..., :3].max() > 1e-4:
            top = float(glow[..., :3].max())
            glow[..., :3] /= top
            glow[..., 3] = 1
            d.update(emit=[top] * 3, emitMap=(self.write(glow, True), [1, 1]))
        if any(n and "Normal" in n.inputs and n.inputs["Normal"].links for n in nodes):
            d.update(normalMap=(self.write(self.bake(ob, "NORMAL", size), False), [1, 1]), normalScale=1.)
        layers = ob.data.uv_layers
        layers.remove(layers["Surf"])
        layers["Paint"].name = "Surf"
        layers["Surf"].active_render = True
        new = as_blender(d, self.folder)
        ob.data.materials.clear()
        ob.data.materials.append(new)
        ob.data.polygons.foreach_set("material_index", np.zeros(len(ob.data.polygons), np.int32))
        return d, new

    def bake_pass(self, ob, size):
        b = self.sc.render.bake
        b.use_pass_direct, b.use_pass_indirect, b.use_pass_color = False, False, True
        return self.bake(ob, "DIFFUSE", size)


def unwrap(ob, name, size):
    """A fresh flat layout in which no two faces share a spot."""
    me = ob.data
    layer = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    me.uv_layers.active = layer
    layer.active_render = False
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=3 / size, area_weight=0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    me.uv_layers.active = me.uv_layers[name]


def as_blender(d, folder):
    """The plain material again inside Blender, so the stored light bounces off the right colours."""
    m = new_material("plain")
    nt = m.node_tree
    s = nt.nodes["Principled BSDF"]
    s.inputs["Roughness"].default_value, s.inputs["Transmission Weight"].default_value = .6, d["glass"]
    def tex(name, srgb):
        t, u = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
        u.uv_map, t.image = "Surf", bpy.data.images.load(os.path.join(folder, name))
        t.image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
        nt.links.new(u.outputs[0], t.inputs[0])
        return t
    t = tex(d["map"][0], True)
    nt.links.new(t.outputs[0], s.inputs["Base Color"])
    if d.get("cut"):
        nt.links.new(t.outputs[1], s.inputs["Alpha"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex(d["roughMap"][0], False).outputs[0], sep.inputs[0])
    nt.links.new(sep.outputs[1], s.inputs["Roughness"])
    nt.links.new(sep.outputs[2], s.inputs["Metallic"])
    if "emitMap" in d:
        nt.links.new(tex(d["emitMap"][0], True).outputs[0], s.inputs["Emission Color"])
        s.inputs["Emission Strength"].default_value = d["emit"][0]
    return m
