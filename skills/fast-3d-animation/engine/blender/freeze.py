"""blender -b -P freeze.py -- '{json options}'   Turns a Blender scene into files the browser can play."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import bpy
import numpy as np
from mathutils import Matrix
import common, light, look, motion, surfaces
from common import YUP, log

LIVE_LAMPS = 4
T0 = time.time()


def picture_size(ob, eyes, width, half):
    """Enough pixels to look sharp at the closest the camera gets, and no more."""
    if ob.get("fast3d_texture"):
        return int(ob["fast3d_texture"])
    me, m = ob.data, np.array(ob.matrix_world)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    lo, hi = co.min(0), co.max(0)
    d = max(.3, min(np.linalg.norm(np.maximum(0, np.maximum(lo - e, e - hi))) for e in eyes))
    area = light.face_areas(me).sum() * abs(np.linalg.det(m[:3, :3])) ** (2 / 3)
    want = np.sqrt(area * 1.6) * width / (2 * d * half)
    return int(2 ** np.clip(np.ceil(np.log2(max(want, 1)) - .3), 7, 12))


def solid(key, ob, m, dg):
    """An independent mesh object with modifiers applied."""
    me = bpy.data.meshes.new_from_object(ob, preserve_all_data_layers=True, depsgraph=dg)
    uvs = me.uv_layers
    use = next((u for u in uvs if u.active_render), None) or uvs.new(name="Surf")
    was = use.name
    use.name = "Surf"
    o = bpy.data.objects.new("fz_" + "_".join(map(str, key)), me)
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = Matrix(m.tolist())
    mats = [s.material.original if s.material else None for s in ob.material_slots] or list(me.materials) or [None]
    while len(me.materials) < len(mats):
        me.materials.append(None)
    for i, mat in enumerate(mats):       # own copies, because the layout got a new name
        mat = mat.copy() if mat else common.new_material("plain")
        me.materials[i] = mat
        for n in mat.node_tree.nodes:
            if n.type in {"UVMAP", "NORMAL_MAP", "TANGENT"} and n.uv_map == was:
                n.uv_map = "Surf"
    if "fast3d_texture" in ob.original:
        o["fast3d_texture"] = ob.original["fast3d_texture"]
    return o, tuple(m.name if m else "" for m in mats)


def only_fog(ob):
    outs = [s.material.node_tree.get_output_node("CYCLES") for s in ob.material_slots if s.material and s.material.node_tree]
    return bool(outs) and all(o and o.inputs["Volume"].links and not o.inputs["Surface"].links for o in outs)


class Film:
    def __init__(self, sc, opt):
        self.sc, self.opt, self.out = sc, opt, opt["out"]
        self.store, self.painter = common.Store(self.out), surfaces.Painter(sc, self.out)
        self.materials, self.parts, self.by_mat, self.painted = [], [], {}, {}

    def material(self, d, folder_images):
        """Registers a plain material and returns its number."""
        d = dict(d)
        for k in ("map", "roughMap", "metalMap", "normalMap", "emitMap"):
            if k in d:
                im, scale = d[k]
                d[k] = [im if isinstance(im, str) else self.painter.keep(im), *scale]
        text = json.dumps(d, sort_keys=True, default=float)
        if text not in self.by_mat:
            self.by_mat[text] = len(self.materials)
            self.materials.append(json.loads(text))
        return self.by_mat[text]

    def dress(self, ob, eyes, half, share):
        """Every material of `ob` as plain values; paints what is not plain. Returns material numbers per slot."""
        plain = [surfaces.simple(s.material) for s in ob.material_slots]
        if all(plain):
            return [self.material(d, True) for d in plain]
        if share in self.painted:
            number, mat, coords = self.painted[share]
            if len(coords) == len(ob.data.loops) * 2:
                ob.data.uv_layers["Surf"].uv.foreach_set("vector", coords)
                ob.data.uv_layers["Surf"].active_render = True
                ob.data.materials.clear(); ob.data.materials.append(mat)
                ob.data.polygons.foreach_set("material_index", np.zeros(len(ob.data.polygons), np.int32))
                return [number]
        size = picture_size(ob, eyes, self.opt["width"], half)
        d, mat = self.painter.paint(ob, size)
        log(f"painted {ob.name[3:]} at {size} px")
        coords = np.empty(len(ob.data.loops) * 2, np.float32)
        ob.data.uv_layers["Surf"].uv.foreach_get("vector", coords)
        number = self.material(d, True)
        if share:
            self.painted[share] = (number, mat, coords)
        return [number]


def corners(me, world=None):
    """Triangles with one entry per different corner: vertex number, normal, both layouts."""
    me.calc_loop_triangles()
    nt, nl = len(me.loop_triangles), len(me.loops)
    get = lambda c, k, n, t: (lambda a: (c.foreach_get(k, a), a)[1])(np.empty(n, t))
    tri, mat = get(me.loop_triangles, "loops", nt * 3, np.int32), get(me.loop_triangles, "material_index", nt, np.int32)
    vert, normal = get(me.loops, "vertex_index", nl, np.int32), get(me.corner_normals, "vector", nl * 3, np.float32).reshape(-1, 3)
    uv = {k: get(me.uv_layers[k].uv, "vector", nl * 2, np.float32).reshape(-1, 2) for k in ("Surf", "Light") if k in me.uv_layers}
    row = np.column_stack([vert, np.round(normal * 200), *[np.round(u * 32768) for u in uv.values()]]).astype(np.int64)
    _, one, back = np.unique(row, axis=0, return_index=True, return_inverse=True)
    return dict(vert=vert[one], normal=normal[one], uv={k: u[one] for k, u in uv.items()}, tri=back.ravel()[tri].reshape(-1, 3).astype(np.uint32), mat=mat, loop=one)


def spots(me):
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def write_part(film, me, slots, kind, **more):
    """One mesh into the numbers file, split by material."""
    c, pos = corners(me), spots(me)
    p, n = pos[c["vert"]], c["normal"]
    if kind == "still":
        p, n = p @ YUP[:3, :3].T, n @ YUP[:3, :3].T
    s, order = film.store, np.argsort(c["mat"], kind="stable")
    ids, count = np.unique(c["mat"][order], return_counts=True)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    groups = [[int(a * 3), int(b * 3), slots[min(i, len(slots) - 1)]] for a, b, i in zip(start, count, ids)]
    part = dict(kind=kind, pos=s.add(p.astype(np.float32)), normal=s.add(np.round(n * 127).astype(np.int8)), index=s.add(c["tri"][order]), groups=groups, **more)
    if "Surf" in c["uv"]:
        part["uv"] = s.add(c["uv"]["Surf"])
    if "Light" in c["uv"]:
        part["uv1"] = s.add(c["uv"]["Light"])
    film.parts.append(part)
    return part, c


def choose_lamps(sc, lamps):
    """The strongest lamps (and every lamp that changes) stay live; the rest go into the stored light."""
    def power(name):
        o, t = bpy.data.objects[name], lamps[name]
        lum = max(float(np.dot(x["color"], [.2, .7, .1])) for x in t if x["on"]) if any(x["on"] for x in t) else 0
        return lum * (1e4 if o.data.type == "SUN" else 1)
    changes = {n for n, t in lamps.items() if any(x != t[0] for x in t)}
    forced = {n: bpy.data.objects[n].get("fast3d") for n in lamps}
    on = [n for n in lamps if power(n) > 0]
    rank = sorted(on, key=lambda n: (forced[n] == "live", n in changes, power(n)), reverse=True)
    live = [n for n in rank if forced[n] != "baked"][:LIVE_LAMPS]
    lost = [n for n in on if n in changes and n not in live]
    if lost:
        log("WARNING these lamps change but are stored as they are on the first frame:", ", ".join(lost))
    return live, changes


def main():
    opt = common.options()
    sc = common.open_scene(opt["source"])
    os.makedirs(opt["out"], exist_ok=True)
    chip = common.use_chip(sc)
    common.match_viewport(sc)
    common.warn_about(sc)
    r = sc.render
    frames = list(range(opt["from"] if opt["from"] is not None else sc.frame_start, (opt["to"] if opt["to"] is not None else sc.frame_end) + 1))
    width, height = [2 * round(x * r.resolution_percentage / 200) for x in (r.resolution_x, r.resolution_y)]
    opt["width"] = width
    log(f"Cycles on {chip}, {len(frames)} frames, {width}x{height}")
    unsupported = [o.name for o in sc.objects if not o.hide_render and (o.type in {"VOLUME", "CURVES", "GREASEPENCIL", "POINTCLOUD"} or any(p.settings.type == "HAIR" and p.settings.render_type == "PATH" for p in o.particle_systems))]
    if unsupported:
        log("WARNING left out (hair, smoke and drawings are not supported):", ", ".join(unsupported))

    places, moving, bends, cams, lamps = motion.play(sc, frames)
    log(f"{len(places)} things: {len(places) - len(moving)} stand still, {len(moving)} move, {len(bends)} of those bend")
    look.table(sc, os.path.join(opt["out"], "look.bin"))
    eyes = [np.array(c["m"][12:15])[[0, 2, 1]] * [1, -1, 1] for c in cams[::max(1, len(cams) // 24)]]
    half = max(.05, min(c["half"][0] for c in cams))
    film = Film(sc, opt)

    # independent copies of everything, at the first frame it exists
    sc.frame_set(frames[0])
    dg = bpy.context.evaluated_depsgraph_get()
    made, shared, left = {}, {}, set(places)
    for i, f in enumerate(frames):
        if not left:
            break
        if i:
            if not any(i in places[k] for k in left):
                continue
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
        for key, ob, m in list(motion.things(sc, dg)):
            if key not in left:
                continue
            left.discard(key)
            family = ("copy", ob.name, ob.data.name) if len(key) > 1 else None
            if only_fog(ob):
                log(f"WARNING {ob.name} is only fog or smoke and is left out")
                continue
            if key in moving and family in shared:       # moving copies share one mesh
                shared[family].append(key)
                continue
            o, mats = solid(key, ob, m, dg)
            kind = family or (("data", ob.original.data.name) if not ob.original.modifiers and key not in bends else None)
            made[key] = (o, kind and (*kind, *mats))
            if key in moving and family:
                shared[family] = [key]
    sc.frame_set(frames[0])
    if not made:
        raise SystemExit("Nothing to show: no visible solid objects.")
    fresh = {o for o, _ in made.values()}
    for o in sc.objects:
        if o.type != "LIGHT" and o not in fresh and o.type != "CAMERA":
            o.hide_render = True
    for key, (o, share) in made.items():
        if key not in moving:
            light.face_out(o, eyes)
        made[key] = (o, film.dress(o, eyes, half, share))
    log(f"surfaces ready after {time.time() - T0:.0f}s")

    # what moves is not in the stored light
    still = [k for k in made if k not in moving]
    count = sum(len(made[k][0].data.vertices) for k in still)
    if count > 4_000_000:
        raise SystemExit(f"The still set has {count / 1e6:.1f} million points. Use fewer copies or simpler models (4 million at most).")
    live, changes = choose_lamps(sc, lamps)
    for key in made:
        if key in moving:
            made[key][0].hide_render = True
    for n in changes:
        bpy.data.objects[n].hide_render = n not in live and not lamps[n][0]["on"]
    for n in lamps:
        bpy.data.objects[n].visible_camera = False

    write_movers(film, sc, frames, places, made, moving, bends, shared)
    spot, (lo, hi) = middle(places, moving, made, cams), bounds(places, made)
    probe = look.panorama(sc, spot, 512, 128, os.path.join(opt["out"], "around"))
    stored = room = None
    if still:
        stored, joined = write_still(film, sc, [made[k] for k in still], [bpy.data.objects[n] for n in live], eyes)
        room = look.room(joined, spot)
    hidden = [o for o in sc.objects if not o.hide_render]
    for o in hidden:
        o.hide_render = True
    sky = look.panorama(sc, (0, 0, 0), 2048, 16, os.path.join(opt["out"], "sky"))
    film.store.close()
    types = {n: bpy.data.objects[n].data.type for n in live}
    spin = {n: lamps[n] if n in changes else lamps[n][:1] for n in live}
    json.dump(dict(width=width, height=height, fps=r.fps / r.fps_base, first=frames[0], frames=len(frames), shutter=r.motion_blur_shutter if r.use_motion_blur else 0,
                   materials=film.materials, parts=film.parts, cameras=cams, lamps=[dict(name=n, type=types[n], keys=spin[n]) for n in live],
                   stored=stored, around=probe, room=room, sky=sky, box=[lo, hi], moving=len(moving)), open(os.path.join(opt["out"], "scene.json"), "w"))
    log(f"done in {time.time() - T0:.0f}s. Live lamps: {', '.join(live) or 'none'}")


def bounds(places, made):
    c = []
    for key, (o, _) in made.items():
        for b in o.bound_box:
            v = np.array([*b, 1.])
            c += [(m @ v)[:3] for m in list(places[key].values())[::8]]
    c = np.array(c) @ YUP[:3, :3].T
    return c.min(0).tolist(), c.max(0).tolist()


def middle(places, moving, made, cams):
    """Where the surroundings are photographed from: the middle of what moves, or in front of the camera."""
    pts = [(m @ np.append(np.mean(made[k][0].bound_box, axis=0), 1))[:3] for k in made if k in moving for m in list(places[k].values())[::10]]
    if pts:
        return np.mean(pts, axis=0).tolist()
    m = np.array(cams[0]["m"]).reshape(4, 4).T
    p = m[:3, 3] - m[:3, 2] * (cams[0]["focus"] or 2)
    return [p[0], -p[2], p[1]]


def write_movers(film, sc, frames, places, made, moving, bends, shared):
    bent = []
    for key, (o, slots) in made.items():
        if key not in moving:
            continue
        keys = next((v for f, v in shared.items() if v[0] == key), [key])
        m = np.zeros((len(keys), len(frames), 16), np.float32)      # all zero = not there on that frame
        for j, k in enumerate(keys):
            for i, x in places[k].items():
                m[j, i] = (YUP @ x).T.ravel()
        part, c = write_part(film, o.data, slots, "bend" if key in bends else "move", name="_".join(map(str, key)), copies=len(keys), places=film.store.add(m))
        if key in bends:
            bent.append((key, part, c, len(o.data.vertices), len(o.data.loops)))
    if not bent:
        return
    shapes = {b[0]: ([], []) for b in bent}
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for key, part, c, nv, nl in bent:
            me = bpy.data.objects[motion.source_of(key)].evaluated_get(dg).to_mesh()
            if len(me.vertices) != nv or len(me.loops) != nl:
                raise SystemExit(f"{key[0]} changes its number of points during the film (fluid, boolean or remesh). That is not supported: render this shot in Blender, or replace the effect.")
            n = np.empty(nl * 3, np.float32)
            me.corner_normals.foreach_get("vector", n)
            shapes[key][0].append(spots(me)[c["vert"]])
            shapes[key][1].append(np.round(n.reshape(-1, 3)[c["loop"]] * 127).astype(np.int8))
            bpy.data.objects[motion.source_of(key)].evaluated_get(dg).to_mesh_clear()
    sc.frame_set(frames[0])
    for key, part, *_ in bent:
        part["posAll"], part["normalAll"] = film.store.add(np.stack(shapes[key][0]).astype(np.float32)), film.store.add(np.stack(shapes[key][1]))
        log(f"saved the movement of {key[0]}")


def write_still(film, sc, made, live, eyes):
    """Joins everything that stands still, stores its light, writes it out."""

    for i, (o, slots) in enumerate(made):
        for u in [u.name for u in o.data.uv_layers if u.name != "Surf"]:
            o.data.uv_layers.remove(o.data.uv_layers[u])
        front = o.matrix_world.inverted_safe().transposed().to_3x3() @ o.data.polygons[0].normal if o.data.polygons else None
        o.data.transform(o.matrix_world)
        if front and front.dot(o.data.polygons[0].normal) < 0:       # mirrored things come out inside out
            o.data.flip_normals()
        o.matrix_world = Matrix.Identity(4)
        o.data.attributes.new("fz_owner", "INT", "FACE").data.foreach_set("value", np.full(len(o.data.polygons), i, np.int32))
        for j, n in enumerate(slots):
            o.data.materials[j] = o.data.materials[j].copy()
            o.data.materials[j]["fz"] = n
    bpy.ops.object.select_all(action="DESELECT")
    for o, _ in made:
        o.select_set(True)
    bpy.context.view_layer.objects.active = made[0][0]
    if len(made) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    size = film.opt["light"]
    owner = np.empty(len(ob.data.polygons), np.int32)        # joining shuffles the order, so every face remembers its thing
    ob.data.attributes["fz_owner"].data.foreach_get("value", owner)
    light.layout(ob, owner, eyes, size)
    a = light.store(sc, ob, live, size, film.opt["samples"])
    a.astype(np.float16).tofile(os.path.join(film.out, "light.bin"))
    write_part(film, ob.data, [s.material["fz"] for s in ob.material_slots], "still", name="still")
    return size, ob


main()
