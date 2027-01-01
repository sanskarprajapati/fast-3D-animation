"""The scene's own colour look (AgX, Filmic, Standard, exposure, gamma) as a 3D table, and 360 degree pictures of the surroundings."""
import glob, os
import bpy
import numpy as np
from common import log, pixels

N, LOW, HIGH = 64, -12.0, 5.0   # table size and range in stops; finish.js uses the same numbers


def table(sc, path):
    v = sc.view_settings
    g = 2 ** (LOW + (HIGH - LOW) * np.arange(N) / (N - 1))
    x = np.stack(np.meshgrid(g, g, g, indexing="ij")[::-1], -1).astype(np.float32).reshape(-1, 3)
    x = np.ascontiguousarray(x * np.float32(2 ** v.exposure))
    try:
        import PyOpenColorIO as ocio
        root = bpy.utils.resource_path("LOCAL")
        cfg = ocio.Config.CreateFromFile(glob.glob(os.path.join(root, "datafiles/colormanagement/config.ocio"))[0])
        p = ocio.LegacyViewingPipeline()
        p.setDisplayViewTransform(ocio.DisplayViewTransform(src="scene_linear", display=sc.display_settings.display_device, view=v.view_transform))
        if v.look != "None":
            p.setLooksOverrideEnabled(True)
            p.setLooksOverride(v.look)
        p.getProcessor(cfg).getDefaultCPUProcessor().applyRGB(x)
    except Exception as e:   # older Blender without the colour library: plain sRGB, said out loud
        log("WARNING colour look not available, using plain sRGB:", e)
        x = np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
    x = np.clip(x, 0, 1) ** (1 / v.gamma)
    np.c_[x, np.ones(len(x), np.float32)].astype(np.float16).tofile(path)


def panorama(sc, place, width, samples, path):
    """What you would see all around from `place`, as light values."""
    cam = bpy.data.objects.new("fast3d_pano", bpy.data.cameras.new("fast3d_pano"))
    sc.collection.objects.link(cam)
    cam.location, cam.rotation_euler = place, (np.pi / 2, 0, 0)
    cam.data.type, cam.data.panorama_type, cam.data.clip_start = "PANO", "EQUIRECTANGULAR", .01
    r, old = sc.render, sc.camera
    sc.camera = cam
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_motion_blur, r.film_transparent = width, width // 2, 100, False, False
    r.use_border = r.use_compositing = r.use_sequencer = False
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "OPEN_EXR", "RGBA", "32"
    sc.cycles.samples, sc.cycles.use_denoising = samples, True
    r.filepath = path + ".exr"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path + ".exr")
    im.colorspace_settings.name = "Non-Color"
    a = np.roll(pixels(im), -width // 4, axis=1)   # the browser starts its panorama a quarter turn away
    np.minimum(a, 2000).astype(np.float16).tofile(path + ".bin")
    bpy.data.images.remove(im)
    os.remove(path + ".exr")
    sc.camera = old
    bpy.data.objects.remove(cam)
    return [width, width // 2]


def room(ob, eye):
    """If the spot is indoors: how far away the walls, floor and ceiling are. Outdoors: None."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    me = ob.data
    tree = BVHTree.FromPolygons([v.co[:] for v in me.vertices], [p.vertices[:] for p in me.polygons])
    k = np.arange(600) + .5
    z, a = 1 - 2 * k / 600, 2.39996 * k
    rays = np.column_stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z])
    hits = [(d, tree.ray_cast(Vector(eye), Vector(d))[0]) for d in rays]
    hits = [(d, np.array(h)) for d, h in hits if h is not None]
    if len(hits) < .75 * len(rays):
        return None
    low, high = np.zeros(3), np.zeros(3)
    for axis in range(3):
        for side, out in ((-1, low), (1, high)):
            far = [h[axis] for d, h in hits if d[axis] * side > .6]
            out[axis] = np.percentile(far, 85 if side > 0 else 15) if far else eye[axis] + side * 5
    log("indoors: walls at", low.round(2).tolist(), high.round(2).tolist())
    return dict(low=[low[0], low[2], -high[1]], high=[high[0], high[2], -low[1]], eye=[eye[0], eye[2], -eye[1]])
