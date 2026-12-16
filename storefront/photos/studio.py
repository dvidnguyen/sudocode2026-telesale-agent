"""Studio for product photos (Blender Cycles): materials, shapes, window light with leaf shadows, camera. See `render.py`."""
import math
import random
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector
from PIL import Image, ImageChops

OUT = Path(__file__).resolve().parents[1] / "web" / "anh"
TMP = Path(tempfile.mkdtemp())
DRAFT = "--draft" in sys.argv


# ---------- materials ----------
def mat(name, color, rough=.5, metal=0., sss=0., trans=0., bump=0., bscale=40., spec=.5, decal=None, coat=0., mottle=0.):
    color = tuple(c ** 2.2 for c in color)        # colours are written as seen on screen
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]; set_ = lambda k, v: b.inputs[k].__setattr__("default_value", v)
    set_("Roughness", rough); set_("Metallic", metal); set_("Subsurface Weight", sss); set_("Subsurface Radius", (.06, .04, .03))
    set_("Transmission Weight", trans); set_("Specular IOR Level", spec); set_("Coat Weight", coat)
    set_("Base Color", (*color, 1)); col = None
    tc = N.new("ShaderNodeTexCoord")
    if mottle:
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 2.2; n.inputs["Detail"].default_value = 9
        r = N.new("ShaderNodeMix"); r.data_type = "RGBA"; L.new(tc.outputs["Object"], n.inputs["Vector"]); L.new(n.outputs["Fac"], r.inputs["Factor"])
        r.inputs[6].default_value = (*[c * (1 - mottle) for c in color], 1); r.inputs[7].default_value = (*[min(1, c * (1 + mottle)) for c in color], 1)
        col = r.outputs[2]; L.new(col, b.inputs["Base Color"])
    if decal:
        uv = N.new("ShaderNodeUVMap"); im = N.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(decal[0]); im.extension = "CLIP"; im.interpolation = "Cubic"
        mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(uv.outputs[0], im.inputs[0]); L.new(im.outputs["Alpha"], mx.inputs["Factor"])
        mx.inputs[6].default_value = (*color, 1)
        if col: L.new(col, mx.inputs[6])
        L.new(im.outputs["Color"], mx.inputs[7]); L.new(mx.outputs[2], b.inputs["Base Color"])
    if bump:
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = bscale; n.inputs["Detail"].default_value = 8; bp = N.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = .02
        L.new(tc.outputs["Object"], n.inputs["Vector"]); L.new(n.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    return m


def mesh(name, verts, faces, m, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    if uvs:
        layer = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            us = [uvs[v] for v in poly.vertices]
            for li, v in zip(poly.loop_indices, poly.vertices): layer.data[li].uv = uvs[v]
            if max(u[0] for u in us) - min(u[0] for u in us) > 1.5:      # the seam at the back
                for li in poly.loop_indices: layer.data[li].uv = (-9, -9)
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); o.data.materials.append(m); bpy.context.collection.objects.link(o); return o


def rounded(points, steps=7):
    """Profile [(r, z, fillet)] → points with rounded corners."""
    out = []
    for i, (r, z, f) in enumerate(points):
        if not f or i in (0, len(points) - 1): out.append((r, z)); continue
        p = Vector((r, z)); a = (Vector(points[i - 1][:2]) - p).normalized(); b = (Vector(points[i + 1][:2]) - p).normalized()
        for k in range(steps + 1):
            t = k / steps; q = (1 - t) ** 2 * (p + a * f) + 2 * t * (1 - t) * p + t * t * (p + b * f); out.append((q.x, q.y))
    return out


def lathe(name, profile, m, at=(0, 0, 0), lab=None, lab_z=0., n=128, shape=None):
    """Turn a profile. lab = (path, w, h) is wrapped on the front with its bottom edge at lab_z."""
    pts = rounded(profile); fine = []
    for a, b in zip(pts, pts[1:]):      # long straight runs need no extra rows
        fine.append(a)
    fine.append(pts[-1]); verts, uvs, faces = [], [], []
    for r, z in fine:
        for j in range(n):
            t = 2 * math.pi * (j / n) ; t0 = t - math.pi          # 0 = front (−y)
            x, y = r * math.sin(t0), -r * math.cos(t0)
            if shape: x, y, z2 = shape(x, y, z)
            else: z2 = z
            verts.append((x + at[0], y + at[1], z2 + at[2]))
            uvs.append((t0 * r / lab[1] + .5, (z - lab_z) / lab[2]) if lab else (0, 0))
    for i in range(len(fine) - 1):
        for j in range(n): faces.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
    return mesh(name, verts, faces, m, uvs if lab else None)


def leaf(x, y, z, s, rot, m, curl=.25):
    verts, faces = [], []; nu, nv = 26, 11
    for i in range(nu + 1):
        u = i / nu; w = .24 * math.sin(math.pi * u ** .85) ** .85
        for j in range(nv):
            v = (j / (nv - 1) - .5) * 2; verts.append((u, v * w, curl * math.sin(u * math.pi) * .6 + .28 * abs(v) * w + .012 * math.sin(u * 40) * abs(v)))
    for i in range(nu):
        for j in range(nv - 1): faces.append((i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j))
    o = mesh("leaf", verts, faces, m); o.modifiers.new("t", "SOLIDIFY").thickness = .012; o.location = (x, y, z); o.scale = (s,) * 3; o.rotation_euler = rot; return o


# ---------- scene ----------
def stage(wall, stone, shade=1):
    wall, stone = ([a * .62 + b * .38 for a, b in zip(c, (.93, .895, .84))] for c in (wall, stone))      # keep every set near the warm stone of the page
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    mesh("wall", [(-6, 1.9, -1), (6, 1.9, -1), (6, 1.9, 6), (-6, 1.9, 6)], [(0, 1, 2, 3)], mat("wall", wall, .95, bump=.5, bscale=3.5, mottle=.07), smooth=False)
    mesh("floor", [(-6, -4, 0), (6, -4, 0), (6, 1.9, 0), (-6, 1.9, 0)], [(0, 1, 2, 3)], mat("stone", stone, .7, bump=.35, bscale=9, mottle=.1), smooth=False)
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 4.3; sun.angle = math.radians(2.4); sun.color = (1, .91, .79); so = bpy.data.objects.new("sun", sun)
    d = Vector((1.05, 1.0, -1.15)).normalized(); so.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(so)
    fill = bpy.data.lights.new("fill", "AREA"); fill.energy = 34; fill.size = 3.2; fill.color = (.93, .96, 1); fo = bpy.data.objects.new("fill", fill); fo.location = (2.6, -2.8, 2.4)
    fo.rotation_euler = (Vector((0, 0, .6)) - fo.location).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(fo)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.9, .88, .86, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .42
    if shade:       # leaves outside the window: their soft shadow falls on the wall and the floor
        r = random.Random(11); black = mat("gobo", (.02, .03, .02), 1); c = Vector((0, .9, 1.0)) - d * 4.2; side = d.cross(Vector((0, 0, 1))).normalized(); up = side.cross(d)
        for b in range(5):
            base = c + side * r.uniform(-2.2, 1.6) + up * r.uniform(.5, 1.5); dirn = (side * r.uniform(-.8, .8) - up).normalized()
            for k in range(9):
                p = base + dirn * k * .17; s = r.uniform(.26, .4); a = r.uniform(0, 6.3)
                leaf(p.x, p.y, p.z, s, (r.uniform(-.6, .6) + .8, r.uniform(-.6, .6), a), black)
    return sc


def camera(sc, z=.72, dist=4.6, look=.66, lens=70, focus=0.):
    cam = bpy.data.cameras.new("c"); cam.lens = lens; cam.sensor_width = 36; o = bpy.data.objects.new("c", cam); o.location = (0, -dist, z + .34); sc.collection.objects.link(o)
    o.rotation_euler = (Vector((0, 0, look)) - o.location).to_track_quat("-Z", "Y").to_euler(); cam.dof.use_dof = True; cam.dof.focus_distance = dist - .2 + focus; cam.dof.aperture_fstop = 1.6; sc.camera = o


def shoot(sc, sku, size=(1200, 1350)):
    sc.render.engine = "CYCLES"; c = sc.cycles; c.samples = 48 if DRAFT else 256; c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"; c.max_bounces = 10
    p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "METAL"; p.get_devices()
    for d in p.devices: d.use = d.type == "METAL"
    c.device = "GPU"; sc.render.resolution_x, sc.render.resolution_y = [n * 45 // 100 for n in size] if DRAFT else size
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = .42
    png = TMP / f"{sku}.png"; sc.render.filepath = str(png); bpy.ops.render.render(write_still=True)
    im = Image.open(png).convert("RGB"); im = ImageChops.add(im, Image.effect_noise(im.size, 5).convert("RGB"), 1, -128)      # a little film grain
    OUT.mkdir(parents=True, exist_ok=True); im.save((TMP.parent / f"draft-{sku}.png") if DRAFT else OUT / f"{sku}.webp", quality=88); print("done", sku, flush=True)
