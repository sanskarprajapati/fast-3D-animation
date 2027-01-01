"""A wooden toy train goes round its track on a table by a sunny window. 10 seconds, plain Blender Python, no downloads."""
import math, random
import bpy
from mathutils import Matrix, Vector

FPS, LAST = 30, 300
STRAIGHT, TURN = 1.7, .95            # the track: two straights and two half circles
SPEED = 1.15                         # metres a second
sc = bpy.context.scene
random.seed(4)


def setup():
    sc.frame_start, sc.frame_end, sc.render.fps = 1, LAST, FPS
    sc.render.resolution_x, sc.render.resolution_y, sc.render.use_motion_blur = 1920, 1080, True
    sc.view_settings.view_transform, sc.view_settings.look, sc.view_settings.exposure = "AgX", "AgX - Medium High Contrast", .35


def plain(name, color, rough=.45, metal=0., coat=0.):
    m = bpy.data.materials.new(name)
    if not m.node_tree:      # Blender 4
        m.use_nodes = True
    s = m.node_tree.nodes["Principled BSDF"].inputs
    s["Base Color"].default_value, s["Roughness"].default_value, s["Metallic"].default_value, s["Coat Weight"].default_value = (*color, 1), rough, metal, coat
    return m


def wood(name, dark, light, scale, stretch=(1, 9, 9), rough=.45):
    """Wood grain from Blender's own noise. Freezing paints it into pictures."""
    m = bpy.data.materials.new(name)
    if not m.node_tree:      # Blender 4
        m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    s = n["Principled BSDF"]
    co, mp, a, b, ramp, mix, bump = [n.new("ShaderNode" + k) for k in ("TexCoord", "Mapping", "TexNoise", "TexNoise", "ValToRGB", "Math", "Bump")]
    mp.inputs["Scale"].default_value = [scale * x for x in stretch]
    a.inputs["Scale"].default_value, a.inputs["Detail"].default_value, a.inputs["Distortion"].default_value = 1.2, 6, 1.1
    b.inputs["Scale"].default_value, b.inputs["Detail"].default_value = 9, 4
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .32, .68
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    mix.operation, mix.use_clamp = "MULTIPLY_ADD", True
    mix.inputs[1].default_value, mix.inputs[2].default_value = .35, rough - .17
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .25, .004
    for x, y in ((co.outputs["Object"], mp.inputs[0]), (mp.outputs[0], a.inputs["Vector"]), (mp.outputs[0], b.inputs["Vector"]), (a.outputs[0], ramp.inputs[0]), (ramp.outputs[0], s.inputs["Base Color"]),
                 (b.outputs[0], mix.inputs[0]), (mix.outputs[0], s.inputs["Roughness"]), (b.outputs[0], bump.inputs["Height"]), (bump.outputs[0], s.inputs["Normal"])):
        l.new(x, y)
    return m


def put(ob, mat, parent=None, soft=0.):
    for c in ob.users_collection:
        c.objects.unlink(ob)
    sc.collection.objects.link(ob)
    ob.data.materials.append(mat)
    if soft:
        b = ob.modifiers.new("soft", "BEVEL")
        b.width, b.segments, b.limit_method = soft, 4, "ANGLE"
        ob.data.shade_smooth()
        ob.modifiers.new("normals", "WEIGHTED_NORMAL").keep_sharp = True
    ob.parent = parent
    return ob


def block(at, size, mat, parent=None, soft=.02, turn=0.):
    bpy.ops.mesh.primitive_cube_add(size=1)
    ob = bpy.context.object
    ob.data.transform(Matrix.Diagonal((*size, 1)))
    ob.location, ob.rotation_euler.z = at, turn
    return put(ob, mat, parent, soft)


def tube(at, radius, depth, mat, parent=None, axis="Z", soft=.015, top=None):
    bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=radius, radius2=top or radius, depth=depth)
    ob = bpy.context.object
    if axis != "Z":
        ob.data.transform(Matrix.Rotation(math.pi / 2, 4, "X" if axis == "Y" else "Y"))
    ob.location = at
    return put(ob, mat, parent, soft)


def along(d):
    """Point and heading on the track after d metres."""
    half, whole = math.pi * TURN, 2 * STRAIGHT + 2 * math.pi * TURN
    d %= whole
    if d < STRAIGHT:
        return Vector((-STRAIGHT / 2 + d, -TURN, 0)), 0
    d -= STRAIGHT
    if d < half:
        a = d / TURN
        return Vector((STRAIGHT / 2 + TURN * math.sin(a), -TURN * math.cos(a), 0)), a
    d -= half
    if d < STRAIGHT:
        return Vector((STRAIGHT / 2 - d, TURN, 0)), math.pi
    a = (d - STRAIGHT) / TURN
    return Vector((-STRAIGHT / 2 - TURN * math.sin(a), TURN * math.cos(a), 0)), math.pi + a


def track(mat):
    """A flat wooden profile with two grooves, swept round the loop."""
    side = [(-.21, 0), (-.21, .05), (-.2, .06), (-.145, .06), (-.14, .04), (-.1, .04), (-.095, .06), (.095, .06), (.1, .04), (.14, .04), (.145, .06), (.2, .06), (.21, .05), (.21, 0)]
    whole, steps, verts, faces, k = 2 * STRAIGHT + 2 * math.pi * TURN, 360, [], [], len(side)
    for i in range(steps):
        p, a = along(whole * i / steps)
        out = Vector((math.sin(a), -math.cos(a), 0))
        verts += [p + out * x + Vector((0, 0, z)) for x, z in side]
    for i in range(steps):
        faces += [(i * k + j, (i + 1) % steps * k + j, (i + 1) % steps * k + (j + 1) % k, i * k + (j + 1) % k) for j in range(k)]
    me = bpy.data.meshes.new("track")
    me.from_pydata(verts, [], faces)
    return put(bpy.data.objects.new("track", me), mat)


def car(name, lead, body, trim, dark, load=None):
    """One car and its wheels; every frame it is placed on the track, and its wheels turn by the distance travelled."""
    root = bpy.data.objects.new(name, None)
    sc.collection.objects.link(root)
    block((0, 0, .15), (.5, .27, .06), dark, root)
    wheels = []
    for x in (-.15, .15):
        for y in (-.125, .125):
            w = tube((x, y, .105), .065, .035, trim, root, "Y", .008)
            pin = tube((x, y * 1.16, .105), .018, .012, dark, root, "Y", .003)
            spoke = block((0, 0, 0), (.09, .04, .016), dark, w, .003)
            spoke.location.y = math.copysign(.004, y)
            wheels.append(w)
    if load == "engine":
        tube((.07, 0, .28), .105, .36, body, root, "X")
        tube((.262, 0, .28), .085, .03, trim, root, "X", .008)
        tube((.17, 0, .43), .035, .12, dark, root, top=.05)
        tube((.03, 0, .4), .04, .05, trim, root)
        block((-.16, 0, .33), (.17, .25, .3), body, root)
        block((-.16, 0, .36), (.1, .262, .11), dark, root, .004)
        block((-.16, 0, .5), (.23, .31, .035), trim, root, .012)
    else:
        block((0, 0, .23), (.47, .26, .1), body, root)
        if load:
            load(root)
    for f in range(1, LAST + 2):
        d = .2 + (f - 1) / FPS * SPEED - lead
        p, a = along(d)
        root.location, root.rotation_euler.z = p + Vector((0, 0, .002 * math.sin(d * 31))), a
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", index=2, frame=f)
        for w in wheels:
            w.rotation_euler.y = d / .065
            w.keyframe_insert("rotation_euler", index=1, frame=f)
    return root


def curtain(mat, x0, x1, phase):
    """Hanging cloth; its folds breathe with the air from the window (shape keys)."""
    nx, nz, verts = 90, 50, []
    shape = lambda u, v, s: (x0 + (x1 - x0) * u, 2.52 + .05 * math.sin(u * 46 + phase) * (.5 + .5 * v) + s * v ** 1.6 * (-.16 * math.sin(u * 5 + phase) - .1), 3.5 - 3.6 * v)
    grid = [(i / (nx - 1), j / (nz - 1)) for j in range(nz) for i in range(nx)]
    me = bpy.data.meshes.new("curtain")
    me.from_pydata([shape(u, v, 0) for u, v in grid], [], [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(nz - 1) for i in range(nx - 1)])
    me.shade_smooth()
    ob = put(bpy.data.objects.new("curtain", me), mat)
    ob.shape_key_add(name="still")
    k = ob.shape_key_add(name="air")
    for p, (u, v) in zip(k.data, grid):
        p.co = shape(u, v, 1)
    for f in range(1, LAST + 2, 15):
        k.value = .5 + .5 * math.sin(f / FPS * 1.5 + phase)
        k.keyframe_insert("value", frame=f)


def room(table, wall, white):
    block((0, .2, -.1), (6.4, 4.2, .2), table, soft=.03)
    for at, size in (((-3.1, 2.75, 1.6), (3.6, .2, 5)), ((3.1, 2.75, 1.6), (3.6, .2, 5)), ((0, 2.75, -.4), (2.6, .2, 1.6)), ((0, 2.75, 3.75), (2.6, .2, .9))):
        block(at, size, wall, soft=0)
    block((0, 2.6, .43), (2.9, .36, .07), white)
    for x in (-1.3, -.43, .43, 1.3):
        block((x, 2.74, 1.85), (.07 if abs(x) < 1 else .1, .1, 2.9), white, soft=.01)
    for z in (1.4, 2.4, 3.27):
        block((0, 2.74, z), (2.6, .1, .07), white, soft=.01)
    for at, size in (((-4.9, 0, 1.6), (.2, 8, 5)), ((4.9, 0, 1.6), (.2, 8, 5)), ((0, -4, 1.6), (10, .2, 5)), ((0, -.6, 4.2), (10, 7, .2)), ((0, -.6, -1), (10, 7, .2))):
        block(at, size, wall, soft=0)


def toys(paints, pale):
    for i, (x, y, z, t) in enumerate([(-.55, .1, .15, .3), (-.2, .28, .15, -.2), (-.4, .2, .45, .55), (.5, -.05, .15, .15)]):
        block((x, y, z), (.3, .3, .3), paints[i % len(paints)], soft=.025, turn=t)
    tube((.85, .3, .2), .13, .4, pale)
    tube((.85, .3, .52), .17, .24, paints[0], top=.01, soft=.008)
    for i in range(7):
        a = i * 2.4
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=.075)
        ob = bpy.context.object
        ob.data.shade_smooth()
        ob.location = (-1.9 + .2 * math.cos(a) * (1 + i * .25), -1.25 + .12 * math.sin(a) * (1 + i * .2), .075)
        put(ob, paints[i % len(paints)])


def logs(mat):
    def load(root):
        for y, z in ((-.07, .32), (.07, .32), (0, .43)):
            tube((0, y, z), .065, .4, mat, root, "X", .008)
    return load


def cubes(paints):
    def load(root):
        for i, x in enumerate((-.14, .0, .14)):
            block((x, .03 * (-1) ** i, .35), (.12, .12, .12), paints[i], root, .012, .2 * (-1) ** i)
    return load


def lights():
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.data.color = 14, math.radians(.9), (1, .82, .6)
    sun.rotation_euler = Vector((.42, 1, .62)).to_track_quat("Z", "Y").to_euler()
    room_light = bpy.data.objects.new("room", bpy.data.lights.new("room", "AREA"))
    room_light.data.energy, room_light.data.size, room_light.data.color = 60, 2.4, (1, .88, .74)
    room_light.location, room_light.rotation_euler = (1.2, -2.8, 3.9), (math.radians(25), 0, math.radians(15))
    for o in (sun, room_light):
        sc.collection.objects.link(o)
    sc.world = bpy.data.worlds.new("sky")
    if not sc.world.node_tree:
        sc.world.use_nodes = True
    back = sc.world.node_tree.nodes["Background"].inputs
    back[0].default_value, back[1].default_value = (.6, .76, 1, 1), 3


def camera():
    cam, aim = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")), bpy.data.objects.new("aim", None)
    for o in (cam, aim):
        sc.collection.objects.link(o)
    t = cam.constraints.new("TRACK_TO")
    t.target, t.track_axis, t.up_axis, sc.camera = aim, "TRACK_NEGATIVE_Z", "UP_Y", cam
    cam.data.lens, cam.data.dof.use_dof, cam.data.dof.focus_object, cam.data.dof.aperture_fstop = 38, True, aim, .9
    for f, at, look in ((1, (-1.7, -2.5, .55), (-.2, -.9, .25)), (75, (.9, -2.75, .6), (1.15, -.75, .25)), (150, (2.2, -1.9, 1.25), (.75, .5, .2)), (225, (.2, -2.5, 1.55), (-1.0, .45, .2)), (300, (-1.9, -2.5, .75), (-.75, -.8, .25))):
        cam.location, aim.location = at, look
        cam.keyframe_insert("location", frame=f)
        aim.keyframe_insert("location", frame=f)


def main():
    setup()
    red, blue, yellow, green = [plain(n, c, .32, 0, .5) for n, c in (("red", (.5, .035, .02)), ("blue", (.03, .13, .3)), ("yellow", (.75, .36, .03)), ("green", (.06, .22, .09)))]
    beech, oak, brass = wood("beech", (.42, .23, .1), (.62, .4, .2), 1.6), wood("oak", (.1, .045, .02), (.24, .12, .055), .9, rough=.4), plain("brass", (.8, .52, .2), .25, 1)
    dark, white, wall = plain("dark", (.03, .028, .027), .4), plain("white", (.78, .76, .72), .4), plain("wall", (.55, .47, .38), .9)
    room(oak, wall, white)
    curtain(plain("linen", (.75, .7, .6), .9), -2.0, -1.05, 0)
    curtain(bpy.data.materials["linen"], 1.05, 2.0, 2)
    track(beech)
    toys([red, yellow, blue, green], beech)
    car("engine", 0, red, brass, dark, "engine")
    car("logs", .58, green, brass, dark, logs(beech))
    car("bricks", 1.14, blue, brass, dark, cubes([yellow, red, green]))
    car("last", 1.7, yellow, brass, dark, cubes([blue, yellow, red]))
    lights()
    camera()


main()
