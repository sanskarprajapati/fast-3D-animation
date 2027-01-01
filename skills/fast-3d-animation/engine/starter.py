"""Starter scene: a ball rolls past some blocks in soft daylight. Plain Blender Python; change anything."""
import math
import bpy

sc = bpy.context.scene
sc.frame_start, sc.frame_end, sc.render.fps = 1, 120, 30
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.use_motion_blur = True
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"


def paint(name, color, rough=.5, metal=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    s = m.node_tree.nodes["Principled BSDF"].inputs
    s["Base Color"].default_value, s["Roughness"].default_value, s["Metallic"].default_value = (*color, 1), rough, metal
    return m


def add(kind, at, mat, size=(1, 1, 1), round_edges=0.):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=at)
    ob = bpy.context.object
    ob.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False)
    ob.data.materials.append(mat)
    if round_edges:
        b = ob.modifiers.new("round", "BEVEL")
        b.width, b.segments = round_edges, 4
    return ob


add("plane", (0, 0, 0), paint("floor", (.45, .4, .34), .6), (12, 12, 1))
for i, c in enumerate([(.55, .12, .06), (.75, .5, .1), (.1, .25, .32)]):
    add("cube", (-1.2 + i * 1.3, 1.2, .3 + i * .1), paint(f"block{i}", c), (.3, .3, .3 + i * .1), .03)

ball = add("uv_sphere", (-2.5, 0, .25), paint("ball", (.8, .78, .72), .25), (.25, .25, .25))
bpy.ops.object.shade_smooth()
for f, x in ((1, -2.5), (120, 2.5)):
    ball.location.x, ball.rotation_euler.y = x, x / .25
    ball.keyframe_insert("location", frame=f)
    ball.keyframe_insert("rotation_euler", frame=f)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color, sun.rotation_euler = 4, math.radians(2), (1, .9, .75), (math.radians(50), 0, math.radians(35))
sc.collection.objects.link(sun)
sc.world = bpy.data.worlds.new("sky")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (.35, .5, .75, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = .7

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera, cam.data.lens = cam, 40
look = cam.constraints.new("TRACK_TO")
look.target, look.track_axis, look.up_axis = ball, "TRACK_NEGATIVE_Z", "UP_Y"
cam.data.dof.use_dof, cam.data.dof.focus_object, cam.data.dof.aperture_fstop = True, ball, 1.4
for f, at in ((1, (-.5, -5, 1.4)), (120, (.8, -4, 1.1))):
    cam.location = at
    cam.keyframe_insert("location", frame=f)
