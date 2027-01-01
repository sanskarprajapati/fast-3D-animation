"""Finds out what moves. Plays the scene once and writes down where everything is on every frame."""
import bpy
import numpy as np
from common import SOLID, YUP, log


def things(sc, dg):
    """Everything solid on the current frame, copies made by instancing included."""
    for it in dg.object_instances:
        ob = it.object
        if ob.type not in SOLID:
            continue
        owner = it.parent if it.is_instance else ob
        if owner.original.hide_render or not (it.is_instance or it.show_self):
            continue
        key = (owner.name, ob.name, *it.persistent_id) if it.is_instance else (ob.name,)
        yield key, ob, np.array(it.matrix_world, np.float32)


def points(ob):
    me = ob.to_mesh()
    if me is None:
        return np.empty((0, 3), np.float32)
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    ob.to_mesh_clear()
    return a.reshape(-1, 3)


class Changed:
    """Blender says which shapes it had to work out again on each frame; only those can have bent."""

    def __enter__(self):
        self.names = set()
        bpy.app.handlers.frame_change_post.append(self.note)
        return self

    def note(self, sc, dg=None):
        self.names = {u.id.name for u in dg.updates if u.is_updated_geometry} if dg else set()

    def __exit__(self, *_):
        bpy.app.handlers.frame_change_post.remove(self.note)


def source_of(key):
    """Name of the object that owns the shape."""
    return key[1] if len(key) > 1 else key[0]


def camera_at(sc, frame):
    """The active camera, following camera cuts made with timeline markers."""
    cuts = sorted((m for m in sc.timeline_markers if m.camera and m.frame <= frame), key=lambda m: m.frame)
    return cuts[-1].camera if cuts else sc.camera


def lens(sc, dg, cam):
    """Where the camera is and how wide, how blurred and how far it is focused."""
    ev = cam.evaluated_get(dg)
    d, m = ev.data, np.array(ev.matrix_world, np.float32)
    m[:3, :3] /= np.linalg.norm(m[:3, :3], axis=0)
    c = np.array([v[:] for v in d.view_frame(scene=sc)])
    c = c[:, :2] / -c[:, 2:3]
    lo, hi = c.min(0), c.max(0)
    focus, radius = 0.0, 0.0
    if d.dof.use_dof:
        target = d.dof.focus_object
        focus = d.dof.focus_distance
        if target:
            to = np.array(target.evaluated_get(dg).matrix_world.translation) - m[:3, 3]
            focus = abs(float(to @ m[:3, 2]))
        radius = d.lens / 1000 / (2 * max(d.dof.aperture_fstop, .01))
    return dict(id=cam.name, m=(YUP @ m).T.ravel().round(6).tolist(), half=((hi - lo) / 2).tolist(), mid=((hi + lo) / 2).tolist(),
                near=d.clip_start, far=d.clip_end, focus=focus, lens=radius)


def lamp(dg, ob):
    ev = ob.evaluated_get(dg)
    d = ev.data
    color = np.array(d.color) * d.energy * 2 ** getattr(d, "exposure", 0)
    if getattr(d, "use_temperature", False):
        color = color * np.array(d.temperature_color)
    size = [d.size, d.size_y if d.shape in {"RECTANGLE", "ELLIPSE"} else d.size] if d.type == "AREA" else [0, 0]
    return dict(m=(YUP @ np.array(ev.matrix_world, np.float32)).T.ravel().round(6).tolist(), color=color.tolist(), size=size,
                radius=getattr(d, "shadow_soft_size", 0), angle=getattr(d, "angle", 0), cone=getattr(d, "spot_size", 0), blend=getattr(d, "spot_blend", 0),
                on=not ob.hide_render)


def play(sc, frames):
    """One run through the film. Returns places, which things bend, cameras and lamps per frame."""
    with Changed() as changed:
        return follow(sc, frames, changed)


def follow(sc, frames, changed):
    places, bent, first, cams, lamps = {}, set(), {}, [], {}
    for i, f in enumerate(frames):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for key, ob, m in things(sc, dg):
            places.setdefault(key, {})[i] = m
            name = source_of(key)
            if name not in bent and name not in first or (name in changed.names and name not in bent and not (len(key) > 1 and key[0] == name)):
                p = points(ob)
                if name not in first:
                    first[name] = p
                elif len(p) != len(first[name]) or (len(p) and np.abs(p - first[name]).max() > 1e-5):
                    bent.add(name)
        cams.append(lens(sc, dg, camera_at(sc, f)))
        for ob in bpy.context.view_layer.objects:
            if ob.type == "LIGHT":
                lamps.setdefault(ob.name, []).append(lamp(dg, ob))
        if i % 100 == 99:
            log(f"looked at {i + 1} of {len(frames)} frames")
    n, bends = len(frames), {k for k in places if source_of(k) in bent and not (len(k) > 1 and k[0] == k[1])}
    moving = {k for k, m in places.items() if k in bends or len(m) < n or max(np.abs(x - m[0]).max() for x in m.values()) > 1e-5}
    return places, moving, bends, cams, lamps
