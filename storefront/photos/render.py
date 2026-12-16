"""Illustrative photos of 8 products of the BTC shop. Generic shapes without brand logos; sizes follow the spec sheet.

  uv venv --python 3.11 /tmp/render/v
  uv pip install --python /tmp/render/v/bin/python bpy pillow --extra-index-url https://download.blender.org/pypi/
  /tmp/render/v/bin/python storefront/photos/render.py SHOE.glb [NAME ...] [--draft]

Shoe: "Materials Variants Shoe", (c) 2021 Shopify, CC BY 4.0, recoloured here:
https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/MaterialsVariantsShoe
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bpy
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont
from studio import TMP, camera, lathe, leaf, mat, mesh, shoot, stage

FONT = "/System/Library/Fonts/Avenir Next.ttc"
WHITE, GREY, BLACK = (.92, .92, .91), (.62, .63, .63), (.13, .135, .14)
MIST, SAGE, SAND, BLUSH, SKY = (.80, .83, .84), (.75, .80, .74), (.87, .81, .73), (.90, .80, .77), (.76, .82, .87)


def smooth(o, deg=35):
    for p in o.data.polygons: p.use_smooth = True
    m = o.modifiers.new("n", "WEIGHTED_NORMAL"); m.keep_sharp = True
    return o


def rbox(w, d, h, r, m, at=(0, 0, 0), seg=10, upright=False):
    """Rounded box standing at `at`; upright = only the vertical edges get the big radius."""
    x, y, z = w / 2, d / 2, h
    o = mesh("box", [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)],
             [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)
    if upright:
        a = o.data.attributes.new("bevel_weight_edge", "FLOAT", "EDGE")
        for e in o.data.edges:
            p, q = (o.data.vertices[i].co for i in e.vertices); a.data[e.index].value = 1. if abs(p.z - q.z) > 1e-4 else .14
        b = o.modifiers.new("b", "BEVEL"); b.limit_method = "WEIGHT"
    else: b = o.modifiers.new("b", "BEVEL")
    b.width = r; b.segments = seg; o.location = at
    return smooth(o)


def ball(r, m, at, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=r, location=at); o = bpy.context.object; o.scale = scale; o.data.materials.append(m)
    for p in o.data.polygons: p.use_smooth = True
    return o


def pipe(points, r, m):
    cu = bpy.data.curves.new("pipe", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 8; cu.use_fill_caps = True; cu.resolution_u = 24
    s = cu.splines.new("NURBS"); s.points.add(len(points) - 1); s.use_endpoint_u = True; s.order_u = 4
    for p, c in zip(s.points, points): p.co = (*c, 1)
    o = bpy.data.objects.new("pipe", cu); cu.materials.append(m); bpy.context.collection.objects.link(o); return o


def art(name, w, h, draw, S=900):
    """RGBA image of w×h units painted by draw(ImageDraw, scale)."""
    im = Image.new("RGBA", (int(w * S), int(h * S)), (0, 0, 0, 0)); draw(ImageDraw.Draw(im), S); p = TMP / f"{name}.png"; im.save(p); return str(p), w, h


def sticker(a, at, glow=0., rough=.4):
    """Flat decal facing the camera, centred at `at`."""
    path, w, h = a; x, y, z = at
    o = mesh("decal", [(x - w / 2, y, z - h / 2), (x + w / 2, y, z - h / 2), (x + w / 2, y, z + h / 2), (x - w / 2, y, z + h / 2)], [(0, 1, 2, 3)], mat("decal", (0, 0, 0), rough))
    uv = o.data.uv_layers.new(name="UVMap")
    for li, c in zip(o.data.polygons[0].loop_indices, ((0, 0), (1, 0), (1, 1), (0, 1))): uv.data[li].uv = c
    nt = o.data.materials[0].node_tree; b = nt.nodes["Principled BSDF"]; im = nt.nodes.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(path)
    nt.links.new(im.outputs["Color"], b.inputs["Base Color"]); nt.links.new(im.outputs["Alpha"], b.inputs["Alpha"])
    if glow: nt.links.new(im.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = glow
    return o


def words(s, size, color, track=.0):
    def draw(d, S):
        f = ImageFont.truetype(FONT, int(size * S), index=5); W, H = d.im.size; ws = [f.getlength(c) + track * S for c in s]; x = (W - sum(ws) + track * S) / 2
        for c, w in zip(s, ws): d.text((x, H / 2), c, font=f, fill=color, anchor="lm"); x += w
    return draw


def holes(w, h, step, r, color):
    def draw(d, S):
        y, k = step, 0
        while y < h - step * .5:
            x = step * (1 if k % 2 else .5)
            while x < w - step * .4: d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=color); x += step
            y += step * .87; k += 1
    return draw


def plant(x, y, s=1.):
    """Small pot with broad leaves, behind the product."""
    lathe("pot", [(0, 0, 0), (.15 * s, 0, .02), (.19 * s, .3 * s, .01), (.165 * s, .3 * s, 0), (.16 * s, .25 * s, 0), (0, .25 * s, 0)], mat("pot", (.80, .70, .62), .8, bump=.2, bscale=20, mottle=.1), at=(x, y, 0))
    g = mat("leafy", (.33, .45, .27), .45, bump=.15, bscale=20, mottle=.25); r = random.Random(5)
    for k in range(11): leaf(x, y, .24 * s, r.uniform(.5, .8) * s, (0, -r.uniform(.55, 1.25), k * 2.4 + r.uniform(-.2, .2)), g, curl=.5)


def white(): return mat("white", WHITE, .38, bump=.015, bscale=120)


def grille(w, h, y, z, name):
    """Perforated front panel area."""
    sticker(art(name, w, h, holes(w, h, .032, .0105, (52, 56, 58, 255))), (0, y, z), rough=.9)


def airpure(height, lock, banner=False):
    """AirPure X / Y: 26×26 cm towers of 48 and 52 cm; Y is the round one with a touch ring."""
    sc = stage(SAGE if lock else MIST, SAND); w = .60; h = height; dark = mat("dark", BLACK, .5)
    if lock:
        R = w / 2 + .015; path = art("dots", 1.0, .72, holes(1.0, .72, .030, .0095, (60, 66, 66, 255)), 1100)
        lathe("foot", [(0, 0, 0), (R - .03, 0, 0), (R - .03, .04, 0), (0, .04, 0)], dark)
        lathe("body", [(0, .03, 0), (R, .03, .02), (R, h, .05), (R - .07, h, 0), (0, h - .01, 0)], mat("body", WHITE, .4, bump=.015, bscale=120, decal=path), lab=path, lab_z=.12)
        lathe("outlet", [(R - .065, h + .001, 0), (R - .13, h + .002, 0)], dark); lathe("seam", [(R + .001, .93, 0), (R + .001, .936, 0)], mat("seam", GREY, .6))
        lathe("ring", [(.085, h + .004, 0), (.10, h + .004, 0)], mat("ring", (.45, .75, .72), .3))
        sticker(art("y", .3, .07, words("AIRPURE Y", .036, (90, 96, 98, 255), .008)), (0, -R - .004, 1.03))
    else:
        rbox(w - .05, w - .05, .05, .06, dark, upright=True); rbox(w, w, h - .03, .09, white(), (0, 0, .03), upright=True); grille(w - .15, .52, -w / 2 - .003, .42, "gx")
        rbox(w - .16, w - .16, .012, .05, dark, (0, 0, h - .004), upright=True)
        def panel(d, S):
            W, H = d.im.size; d.ellipse((4, 4, W - 4, H - 4), fill=(38, 42, 44, 255)); f = ImageFont.truetype(FONT, int(.062 * S), index=5); d.text((W / 2, H * .46), "12", font=f, fill=(190, 235, 225, 255), anchor="mm")
            f = ImageFont.truetype(FONT, int(.019 * S), index=5); d.text((W / 2, H * .72), "PM2.5", font=f, fill=(170, 190, 188, 255), anchor="mm")
        sticker(art("px", .17, .17, panel, 1600), (0, -w / 2 - .004, h - .22), glow=.25, rough=.2); sticker(art("x", .3, .07, words("AIRPURE X", .03, (110, 116, 118, 255), .007)), (0, -w / 2 - .004, .09))
    if banner:      # wide: the product with its gift on the right, plain wall on the left for the text
        for o in [o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0] not in ("wall", "floor", "leaf")]: o.location.x += .52
        filter_at(1.10, -.16, .60); plant(1.66, .95, 1.1); camera(sc, look=.60, dist=4.7, lens=50); return sc
    plant(-.72, .75, 1.05); camera(sc, look=.60, dist=4.7); return sc


def xiaomi():
    """27×27×68 cm square tower: perforated lower body, round outlet, small OLED."""
    sc = stage(SKY, SAND); w, h = .56, 1.41; rbox(w, w, h, .05, white(), upright=True)
    for dx in (0,): grille(w - .07, .88, -w / 2 - .003, .50, "g4")
    side = art("g4s", w - .07, .88, holes(w - .07, .88, .032, .0105, (52, 56, 58, 255))); o = sticker(side, (0, -w / 2 - .003, .50), rough=.9); o.rotation_euler = (0, 0, math.pi / 2)
    rbox(w, w, .006, .05, mat("gap", (.4, .41, .41), .7), (0, 0, 1.02), upright=True).scale = (1.003, 1.003, 1)
    lathe("out", [(0, h + .003, 0), (.22, h + .003, 0)], mat("dark", BLACK, .6)); lathe("hub", [(0, h + .012, 0), (.07, h + .012, .004), (.07, h, 0)], white())
    for k in range(1, 5): lathe("r", [(.05 + k * .04, h + .006, 0), (.055 + k * .04, h + .012, 0), (.06 + k * .04, h + .006, 0)], white())
    def oled(d, S):
        W, H = d.im.size; d.ellipse((4, 4, W - 4, H - 4), fill=(20, 22, 24, 255)); d.text((W / 2, H * .44), "008", font=ImageFont.truetype(FONT, int(.05 * S), index=5), fill=(240, 245, 245, 255), anchor="mm"); d.ellipse((W * .42, H * .68, W * .58, H * .72), fill=(110, 210, 150, 255))
    sticker(art("oled", .17, .17, oled, 1600), (0, -w / 2 - .004, 1.22), glow=.3, rough=.15); plant(.72, .7, .95); camera(sc, look=.70, dist=5.3); return sc


def filter_at(x, y, size=1.):
    """Cylinder filter: pleated paper between two rings."""
    old = set(bpy.data.objects); n, R, h = 150, .30, .86; v, f = [], []
    for z in (.07, h - .07):
        for j in range(2 * n): a = math.pi * j / n; r = R - .012 if j % 2 else R - .052; v.append((r * math.sin(a), -r * math.cos(a), z))
    for j in range(2 * n): k = (j + 1) % (2 * n); f.append((j, k, 2 * n + k, 2 * n + j))
    mesh("pleats", v, f, mat("paper", (.95, .95, .93), .9, sss=.1, bump=.1, bscale=60), smooth=False)
    ring = mat("ringm", (.40, .56, .58), .5, bump=.03, bscale=90)
    for z in (0, h - .08): lathe("ring", [(.15, z, 0), (R, z, .012), (R, z + .08, .012), (.15, z + .08, .01), (.15, z, 0)], ring)
    lathe("core", [(.15, .06, 0), (.15, h - .06, 0)], mat("carbon", (.16, .16, .17), .9, bump=.6, bscale=60)); lathe("tape", [(R - .008, .40, 0), (R - .008, .47, 0)], mat("tape", (.93, .93, .91), .8))
    lab = art("fl", .34, .07, words("AIRPURE X / Y", .030, (60, 90, 94, 255), .004)); sticker(lab, (0, -R - .012, .435))
    for o in set(bpy.data.objects) - old: o.location = (x, y, 0); o.scale = (size,) * 3


def filters():
    sc = stage(MIST, SAND); filter_at(0, 0); camera(sc, look=.42, dist=3.7); return sc


def water():
    """Cabinet RO purifier: dark glass front, white frame, two taps over a drip tray."""
    sc = stage(SKY, SAND); w, h, d = .56, 1.42, .42; rbox(w, d, h, .035, white()); y = -d / 2
    rbox(w - .05, .02, .86, .02, mat("glass", (.12, .17, .21), .12, coat=.6), (0, y - .005, .05)); rbox(w - .05, .02, .36, .02, mat("glass2", (.12, .17, .21), .12, coat=.6), (0, y - .005, 1.03))
    rbox(w - .07, .14, .03, .012, mat("tray", (.75, .76, .77), .35, metal=.8), (0, y - .06, .915)); chrome = mat("chrome", (.85, .86, .87), .16, metal=1)
    for x, c in ((-.12, (.22, .48, .78)), (.12, (.80, .28, .24))):
        pipe([(x, y, 1.10), (x, y - .07, 1.115), (x, y - .105, 1.10), (x, y - .105, 1.03)], .016, chrome); ball(.022, mat("cap", c, .35), (x, y - .06, 1.14), (1, 1, .6))
    def drop(dr, S):
        W, H = dr.im.size; pts = [(W / 2 + math.sin(t) * W * .3 * math.sin(t / 2) ** 1.4, H * .5 - math.cos(t) * H * .4) for t in [i * 2 * math.pi / 80 for i in range(81)]]; dr.line(pts, fill=(170, 210, 230, 255), width=7, joint="curve")
        dr.text((W / 2, H * .68), "9", font=ImageFont.truetype(FONT, int(.07 * S), index=5), fill=(200, 226, 238, 255), anchor="mm")
    sticker(art("drop", .22, .26, drop, 1200), (0, y - .018, .52), glow=.15)
    lathe("cup", [(0, 0, 0), (.062, 0, .015), (.075, .19, .004), (.068, .19, .004), (.056, .02, .01), (0, .02, 0)], mat("cup", (.90, .87, .82), .35, bump=.05, bscale=60), at=(.50, -.18, 0))
    camera(sc, look=.70, dist=5.3); return sc


def fryer():
    """6.2 L basket air fryer: rounded dark body, touch panel, pull-out basket with a handle."""
    sc = stage(SAND, SAND); dark = mat("shell", (.19, .195, .20), .42, bump=.02, bscale=140); trim = mat("trim", (.70, .62, .50), .3, metal=1)
    rbox(.82, .86, .92, .24, dark, (0, 0, .03), seg=24); rbox(.6, .6, .05, .06, mat("foot", BLACK, .7), upright=True)
    rbox(.60, .05, .40, .12, mat("basket", (.16, .165, .17), .34), (0, -.415, .14), seg=20, upright=False); rbox(.17, .20, .085, .035, dark, (0, -.53, .33)); rbox(.12, .012, .03, .005, trim, (0, -.632, .36))
    def panel(d, S):
        W, H = d.im.size; d.rounded_rectangle((3, 3, W - 3, H - 3), H * .3, fill=(16, 18, 20, 255)); d.text((W / 2, H * .42), "180°", font=ImageFont.truetype(FONT, int(.075 * S), index=5), fill=(245, 240, 225, 255), anchor="mm")
        for k in range(7): x = W * (.14 + k * .12); d.ellipse((x - 7, H * .76 - 7, x + 7, H * .76 + 7), outline=(205, 200, 185, 255), width=3)
    sticker(art("af", .44, .19, panel, 1500), (0, -.4315, .735), glow=.3, rough=.1)
    red = mat("tomato", (.80, .25, .17), .18, sss=.2, coat=.4); stem = mat("stem", (.32, .42, .2), .6)
    for x, y, r in ((.60, -.36, .062), (.71, -.28, .056), (.66, -.46, .05)): ball(r, red, (x, y, r * .95), (1, 1, .93)); ball(.018, stem, (x, y, r * 1.88), (1.5, 1.5, .4))
    g = mat("leaf", (.34, .46, .22), .5, bump=.2, bscale=22, mottle=.3); leaf(.50, -.52, .01, .24, (.1, 0, -.4), g); camera(sc, look=.46, dist=4.0); return sc


def pump():
    """Double electric breast pump: round base with a handle, two bottles with shields."""
    sc = stage(BLUSH, SAND); pink = mat("base", (.93, .77, .78), .36, bump=.012, bscale=120); milk = mat("milk", WHITE, .35); clear = mat("clear", (.97, .98, .98), .10, trans=.92)
    ball(.40, pink, (-.22, .12, .30), (1, .74, .80)); lathe("foot", [(0, 0, 0), (.27, 0, .01), (.30, .07, 0), (0, .07, 0)], milk, at=(-.22, .12, 0))
    pipe([(-.46, .12, .50), (-.46, .12, .72), (-.36, .12, .80), (-.22, .12, .81), (-.08, .12, .80), (.02, .12, .72), (.02, .12, .50)], .034, milk)
    def panel(d, S):
        W, H = d.im.size; d.rounded_rectangle((3, 3, W - 3, H - 3), H * .36, fill=(250, 248, 246, 255)); d.rounded_rectangle((W * .2, H * .14, W * .8, H * .5), 20, fill=(196, 222, 226, 255)); d.text((W / 2, H * .32), "05", font=ImageFont.truetype(FONT, int(.07 * S), index=5), fill=(60, 84, 92, 255), anchor="mm")
        for k in (.26, .5, .74): d.ellipse((W * k - 19, H * .74 - 19, W * k + 19, H * .74 + 19), outline=(206, 140, 146, 255), width=5)
    sticker(art("pp", .30, .25, panel, 1300), (-.22, -.196, .33), glow=.1).rotation_euler = (0, 0, 0)
    for x, y in ((.36, -.12), (.64, .06)):
        lathe("bottle", [(0, 0, 0), (.105, 0, .02), (.105, .28, .05), (.075, .33, .01), (.075, .36, 0), (.069, .36, 0), (.069, .325, .01), (.099, .275, .05), (.099, .008, .02), (0, .008, 0)], clear, at=(x, y, 0))
        lathe("milk", [(0, .01, 0), (.097, .01, .015), (.097, .15, 0), (0, .15, 0)], mat("liquid", (.97, .95, .90), .4, sss=.3), at=(x, y, 0)); lathe("collar", [(.07, .34, 0), (.092, .34, .006), (.092, .42, .012), (0, .42, 0)], pink, at=(x, y, 0))
        s = lathe("shield", [(.034, 0, 0), (.034, .16, .03), (.135, .27, .01), (.129, .275, .005), (.028, .165, .03), (.028, 0, 0)], clear, at=(0, 0, 0)); s.location = (x, y, .46); s.rotation_euler = (math.radians(58), 0, math.radians(-14)); lathe("neck", [(0, .41, 0), (.045, .41, .01), (.045, .50, .02), (0, .50, 0)], milk, at=(x, y, 0))
    pipe([(.10, .02, .42), (.22, -.12, .34), (.26, -.22, .46), (.36, -.10, .49)], .010, mat("tube", (.93, .94, .94), .25, trans=.5)); camera(sc, look=.40, dist=3.8); return sc


SHOE = next((a for a in sys.argv[1:] if a.endswith(".glb")), None)


def shoe(gain, tint, wall):
    """Pair of running shoes; base colour reduced to grey, then scaled and tinted to the catalog colour."""
    sc = stage(wall, SAND); before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=SHOE); new = [o for o in bpy.data.objects if o not in before]
    src = next(o for o in new if o.type == "MESH"); m = src.data.materials[0]; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = b.inputs["Base Color"].links[0].from_node; tex.image = next(i for i in bpy.data.images if "Street" in i.name)
    hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0; br = nt.nodes.new("ShaderNodeMix"); br.data_type = "RGBA"; br.blend_type = "MULTIPLY"; br.inputs["Factor"].default_value = 1
    ga = nt.nodes.new("ShaderNodeGamma"); ga.inputs["Gamma"].default_value = gain[1]; nt.links.new(tex.outputs["Color"], hs.inputs["Color"]); nt.links.new(hs.outputs[0], ga.inputs[0]); nt.links.new(ga.outputs[0], br.inputs[6]); br.inputs[7].default_value = (*[c * gain[0] for c in tint], 1); nt.links.new(br.outputs[2], b.inputs["Base Color"])
    mw = src.matrix_world.copy(); src.parent = None; src.matrix_world = mw; bpy.context.view_layer.update(); src.data.transform(mw); src.matrix_world.identity()
    vs = [v.co for v in src.data.vertices]; lo = Vector([min(v[i] for v in vs) for i in range(3)]); hi = Vector([max(v[i] for v in vs) for i in range(3)]); k = 1.3 / max(hi - lo)
    for v in src.data.vertices: v.co = Vector(((v.co.x - (lo.x + hi.x) / 2) * k, (v.co.y - (lo.y + hi.y) / 2) * k, (v.co.z - lo.z) * k))
    two = bpy.data.objects.new("two", src.data); bpy.context.collection.objects.link(two)
    src.location = (-.02, -.22, 0); src.rotation_euler = (0, 0, math.radians(14)); two.location = (.12, .34, 0); two.rotation_euler = (0, 0, math.radians(-12)); camera(sc, z=.95, look=.28, dist=4.1); return sc


SHOTS = {
    "SKU-AP-X": lambda: airpure(1.11, False), "SKU-AP-Y": lambda: airpure(1.20, True), "SKU-AP-FLT-X": filters, "SKU-XM-4P": xiaomi, "SKU-WF-RO9": water, "SKU-AF-6L": fryer, "SKU-MB-PUMP1": pump,
    "SKU-SN-RUN2-TRANG": lambda: shoe((1.12, .16), (1, .985, .96), SAGE), "SKU-SN-RUN2-XAM": lambda: shoe((1.6, .62), (.97, .99, 1), BLUSH), "SKU-SN-RUN2-DEN": lambda: shoe((.4, 1.1), (1, 1, 1), SKY),
}

SHOTS["banner-loc-khi"] = lambda: airpure(1.20, True, banner=True)

if __name__ == "__main__":
    for name in [a for a in sys.argv[1:] if not a.startswith("--") and not a.endswith(".glb")] or SHOTS: shoot(SHOTS[name](), name, (2000, 1000) if name.startswith("banner") else (1200, 1350))
