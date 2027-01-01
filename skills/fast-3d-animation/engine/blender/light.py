"""The slow part, done ONE time: Cycles works out the light on everything that stands still and stores it in one picture."""
import bpy
import numpy as np
from common import log, pixels


def face_areas(me):
    a = np.empty(len(me.polygons), np.float32)
    me.polygons.foreach_get("area", a)
    return a


def face_out(ob, eyes):
    """Blender stores light on the front of a face only. Turns faces outwards, or towards the camera for rooms and open sheets."""
    import bmesh
    me, m = ob.data, np.array(ob.matrix_world)
    if me.has_custom_normals or not me.polygons:
        return
    b = bmesh.new()
    b.from_mesh(me)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.to_mesh(me)
    b.free()
    n, c = (np.empty(len(me.polygons) * 3, np.float32) for _ in range(2))
    me.polygons.foreach_get("normal", n)
    me.polygons.foreach_get("center", c)
    n, c, area = n.reshape(-1, 3) @ np.linalg.inv(m[:3, :3]), c.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3], face_areas(me)
    closed = np.linalg.norm((n * area[:, None]).sum(0)) < .1 * np.maximum((np.linalg.norm(n, axis=1) * area).sum(), 1e-12)     # the sides of a body cancel out, those of a sheet do not
    seen = np.mean([np.average(((e - c) * n).sum(1) > 0, weights=np.maximum(area, 1e-12)) for e in eyes])
    if seen < (.02 if closed else .5):
        me.flip_normals()


def layout(ob, owner, eyes, size):
    """One layout for the whole still set. Things near the camera path get more room than things far away."""
    from surfaces import unwrap
    me = ob.data
    unwrap(ob, "Light", size)
    layer = me.uv_layers["Light"].uv
    uv = np.empty(len(me.loops) * 2, np.float32)
    layer.foreach_get("vector", uv)
    uv = uv.reshape(-1, 2)
    start, total, mid = np.empty(len(me.polygons), np.int32), np.empty(len(me.polygons), np.int32), np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("loop_start", start)
    me.polygons.foreach_get("loop_total", total)
    me.polygons.foreach_get("center", mid)
    area, mid = face_areas(me), mid.reshape(-1, 3)
    n = owner.max() + 1
    near = np.full(n, 1e9, np.float32)
    for e in eyes:
        np.minimum.at(near, owner, np.linalg.norm(mid - e, axis=1))
    world = np.bincount(owner, area, n)
    want = world / np.maximum(near, .3) ** 2
    want = np.clip(want, want.sum() * 3e-4, want.sum() * .4)       # nothing vanishes, nothing takes it all
    k = np.sqrt(want / np.maximum(world, 1e-9))
    uv *= np.repeat(k[owner], total)[:, None] if (start[1:] >= start[:-1]).all() else 1
    layer.foreach_set("vector", uv.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=2.5 / size, shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")


def denoise(sc, a):
    """Blender's own denoiser on the stored light. Returns the input unchanged if this Blender cannot do it."""
    h, w = a.shape[:2]
    try:
        import oidn  # noqa: F401  (not shipped with Blender; used only if someone installed it)
    except ImportError:
        pass
    src = bpy.data.images.new("fast3d_noisy", w, h, float_buffer=True)
    src.colorspace_settings.name = "Non-Color"
    src.pixels.foreach_set(a.astype(np.float32).ravel())
    s = bpy.data.scenes.new("fast3d_denoise")
    try:
        if hasattr(s, "compositing_node_group"):
            nt = bpy.data.node_groups.new("fast3d_denoise", "CompositorNodeTree")
            nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            s.compositing_node_group, out = nt, nt.nodes.new("NodeGroupOutput")
        else:
            s.use_nodes = True
            nt = s.node_tree
            nt.nodes.clear()
            out = nt.nodes.new("CompositorNodeComposite")
        i, d = nt.nodes.new("CompositorNodeImage"), nt.nodes.new("CompositorNodeDenoise")
        i.image = src
        nt.links.new(i.outputs[0], d.inputs[0])
        nt.links.new(d.outputs[0], out.inputs[0])
        s.camera = sc.camera
        s.view_settings.view_transform, s.render.engine = "Raw", "CYCLES"
        r = s.render
        r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_compositing = w, h, 100, True
        r.image_settings.file_format, r.image_settings.color_depth = "OPEN_EXR", "32"
        r.filepath = bpy.app.tempdir + "fast3d_clean.exr"
        bpy.ops.render.render(write_still=True, scene=s.name)
        im = bpy.data.images.load(r.filepath)
        im.colorspace_settings.name = "Non-Color"
        b = pixels(im)
        bpy.data.images.remove(im)
        if b.shape != a.shape or abs(b[..., :3].mean() / max(a[..., :3].mean(), 1e-9) - 1) > .15:
            raise RuntimeError("result does not match")
        return b
    except Exception as e:
        log("WARNING stored light was not denoised:", e)
        return a
    finally:
        bpy.data.scenes.remove(s)
        bpy.data.images.remove(src)


def store(sc, ob, live, size, samples):
    """Light without the live lamps' direct part; the browser adds that part itself so that moving things can cast shadows."""
    im = bpy.data.images.new("fast3d_light", size, size, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    for m in {s.material for s in ob.material_slots}:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image, m.node_tree.nodes.active = im, t
    ob.data.uv_layers.active = ob.data.uv_layers["Light"]
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.use_adaptive_sampling = samples, False, False
    total = None
    for part in ({"INDIRECT"}, {"DIRECT"}):
        was = {o: o.hide_render for o in live}
        if part == {"DIRECT"}:
            for o in live:
                o.hide_render = True
        bpy.ops.object.bake(type="DIFFUSE", pass_filter=part, margin=8, use_clear=True, target="IMAGE_TEXTURES")
        for o, h in was.items():
            o.hide_render = h
        a = np.nan_to_num(pixels(im))
        total = a if total is None else total + a
        log(f"light stored: {'bounced' if part == {'INDIRECT'} else 'sky and glow'}")
    total[..., 3] = 1
    return denoise(sc, total)
