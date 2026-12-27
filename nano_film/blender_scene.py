"""Blender entry point, run in factory mode. Inputs are validated data, never scripts."""

import json
import math
from math import pi, radians, sin, cos
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector, Euler, Matrix


def log(event, **data):
    print("NF|" + json.dumps(dict(event=event, **data), ensure_ascii=True), flush=True)


def rgb(value):
    return tuple(((int(value[i : i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)) + (1.0,)


def material(name, color, metal=0.0, rough=0.35, glow=0.0, texture="", bump=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = rgb(color)
    m.use_nodes = True
    tree = m.node_tree
    b = tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = rgb(color)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if glow:
        b.inputs["Emission Color"].default_value = rgb(color)
        b.inputs["Emission Strength"].default_value = glow
    if texture:
        im = tree.nodes.new("ShaderNodeTexImage")
        im.image = bpy.data.images.load(texture, check_existing=True)
        im.projection = "BOX"
        im.projection_blend = 0.36
        coord = tree.nodes.new("ShaderNodeTexCoord")
        tree.links.new(coord.outputs["Generated"], im.inputs["Vector"])
        tree.links.new(im.outputs[0], b.inputs["Base Color"])
    if bump:
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump
        noise.inputs["Detail"].default_value = 2
        node = tree.nodes.new("ShaderNodeBump")
        node.inputs["Strength"].default_value = 0.21
        node.inputs["Distance"].default_value = 0.0015
        tree.links.new(noise.outputs[0], node.inputs["Height"])
        tree.links.new(node.outputs[0], b.inputs["Normal"])
    return m


def link(ob, parent=None):
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    return ob


def empty(name, parent=None, loc=(0, 0, 0)):
    ob = link(bpy.data.objects.new(name, None), parent)
    ob.location = loc
    ob.empty_display_size = 0.12
    return ob


def mesh(name, verts, faces, m, parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(m)
    return link(bpy.data.objects.new(name, me), parent)


def form(kind, name, pos, size, m, parent=None, bevel=0, rot=(0, 0, 0)):
    if kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=1)
    elif kind in ("rod", "disc"):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, vertices=80)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(radius1=0.5, radius2=0.01, depth=1, vertices=64)
    elif kind == "ring":
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.442, minor_radius=0.058, major_segments=96, minor_segments=24
        )
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=48, ring_count=28)
    ob = bpy.context.object
    ob.name = name
    ob.data.transform(Matrix.Diagonal((*size, 1)))
    ob.parent = parent
    ob.location = pos
    ob.rotation_euler = rot
    ob.data.materials.append(m)
    if kind != "cube":
        for f in ob.data.polygons:
            f.use_smooth = len(f.vertices) <= 4
    if bevel:
        q = ob.modifiers.new("Soft edges", "BEVEL")
        q.width = bevel
        q.segments = 5
        q.harden_normals = True
        n = ob.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
        n.keep_sharp = True
    return ob


def sweep(name, fn, radius, mat, parent, steps=100, closed=False):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 1
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    spl = cu.splines.new("POLY")
    spl.points.add(steps - 1)
    for i, pt in enumerate(spl.points):
        pt.co = (*fn(i / (steps if closed else steps - 1)), 1.0)
    spl.use_cyclic_u = closed
    cu.materials.append(mat)
    return link(bpy.data.objects.new(name, cu), parent)


def band(name, parent, m, r, z, depth, angle0, angle1, thick, offset=0):
    verts = []
    faces = []
    steps = 80
    for i in range(steps + 1):
        a = radians(angle0 + (angle1 - angle0) * i / steps)
        for dr, side in ((0, -1), (0, 1), (thick, 1), (thick, -1)):
            verts.append(((r + dr) * cos(a), offset + side * depth * 0.5, z + (r + dr) * sin(a)))
        if i:
            for j in range(4):
                ix = i * 4 + j
                nxt = i * 4 + (j + 1) % 4
                faces.append((ix - 4, nxt - 4, nxt, ix))
    faces.extend([(0, 3, 2, 1), tuple(range(steps * 4, steps * 4 + 4))])
    ob = mesh(name, verts, [tuple(reversed(face)) for face in faces], m, parent)
    b = ob.modifiers.new("Cushioned edges", "BEVEL")
    b.width = min(thick * 0.48, depth * 0.41)
    b.segments = 5
    b.harden_normals = True
    ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return ob


def earpad(parent, m):
    v, f = [], []
    n, k = 100, 32
    for i in range(n):
        a = i * 2 * pi / n
        for j in range(k):
            b = j * 2 * pi / k
            w = 0.135 * cos(b)
            v.append((-0.238 + 0.156 * sin(b), (0.364 + w) * cos(a), (0.500 + w) * sin(a)))
            u = i * k + j
            u2 = i * k + (j + 1) % k
            f.append((u, (u + k) % (n * k), (u2 + k) % (n * k), u2))
    mesh("Memory foam", v, f, m, parent)


def headphones(root, accent, metal, dark, soft, highlight):
    ceramic = material("Ceramic 01", "#faede2", 0.18, 0.24)
    inner = material("Microfibre", "#392f3a", 0.07, 0.68, bump=165)
    copper = material("Champagne edge", "#eba47d", 0.93, 0.18)
    light = material("Indicator", "#fff7eb", 0.04, 0.17, 2)
    band("Flexible crown", root, accent, 1.057, 1.47, 0.392, -4, 184, 0.096)
    band("Inner cushion", root, soft, 0.964, 1.47, 0.346, 19, 161, 0.098)
    for a, b in ((-2, 28), (152, 182)):
        band("Satin pivot", root, metal, 1.045, 1.47, 0.36, a, b, 0.08)
    for y in (-0.185, 0.185):
        band("Polished seam", root, copper, 1.088, 1.47, 0.022, 3, 177, 0.020, y)
    for side in (-1, 1):
        group = empty("Left" if side < 0 else "Right", root, (0.966 * side, 0, 0.783))
        group.rotation_euler = (0, side * radians(9), radians(-18 if side > 0 else 198))

        def pad(name, x, r, d, ma, b=0.02, y=0, z=0):
            return form("disc", name, (x, y, z), (r * 1.23, r, d), ma, group, b, (0, pi / 2, 0))

        def seam(name, x, r, rad, ma):
            return sweep(
                name,
                lambda f: (x, r * cos(f * 2 * pi), 1.23 * r * sin(f * 2 * pi)),
                rad,
                ma,
                group,
                112,
                True,
            )

        pad("Speaker fabric", -0.149, 0.71, 0.048, inner)
        earpad(group, soft)
        seam("Cushion join", -0.15, 0.486, 0.009, dark)
        pad("Anodized chassis", -0.038, 1.012, 0.23, metal, 0.087)
        pad("Elastomer", 0.037, 1.018, 0.031, dark, 0.012)
        pad("Ceramic cup", 0.148, 1.01, 0.215, accent, 0.10)
        seam("Trim", 0.203, 0.469, 0.012, copper)
        pad("Inset", 0.241, 0.824, 0.031, metal, 0.014)
        pad("Enamel face", 0.252, 0.785, 0.039, ceramic, 0.018)
        seam("Edge light", 0.267, 0.373, 0.0058, copper)
        # A simple debossed equalizer mark, mirrored on the second cup.
        for n, h in enumerate((0.084, 0.17, 0.248, 0.136, 0.075)):
            form("cube", "Equalizer", (0.278, (n - 2) * 0.043, 0), (0.013, 0.022, h), copper, group, 0.006)
        for n in range(9):
            a = 1.5 * pi + (n - 4) * 0.037
            pad("Acoustic port", 0.276, 0.012, 0.008, dark, 0.002, 0.31 * cos(a), 0.378 * sin(a))
        form("cube", "Touch key", (0.055, -0.491, -0.046), (0.080, 0.055, 0.197), metal, group, 0.025)
        form("bead", "Signal", (0.06, -0.507, 0.105), (0.026, 0.021, 0.022), light, group)
        pin = empty("Armature", root, (side * 1.110, 0, 1.37))
        form("cube", "Slider", (0, 0, 0), (0.099, 0.285, 0.38), metal, pin, 0.046)
        form("cube", "Soft joint", (0, 0, 0.122), (0.126, 0.325, 0.065), dark, pin, 0.024)
        form("rod", "Pin", (side * 0.045, 0, -0.06), (0.125, 0.125, 0.04), copper, pin, 0.015, (0, pi / 2, 0))
        for mult in (-1, 1):
            a = Vector((side * 1.11, mult * 0.085, 1.29))
            b = group.matrix_basis @ Vector((0.035, mult * 0.494, 0.012))
            c = Vector((side * 1.11, mult * 0.56, 1.36))
            sweep(
                "Suspension",
                lambda t: a * (1 - t) ** 2 + c * 2 * t * (1 - t) + b * t * t,
                0.032,
                metal,
                root,
                24,
            )


def sculpture(root, a, b, c, d, e):
    for i in range(3):
        ob = empty("Orbit " + str(i), root, (0, 0, 1.4))
        ob.rotation_euler = (radians(39 + 22 * i), radians(-30 + 39 * i), i * 1.14)
        sweep(
            "Halo",
            lambda t: (1.13 * cos(t * 2 * pi), 1.13 * sin(t * 2 * pi), 0),
            0.028 if i else 0.062,
            (a, b, e)[i],
            ob,
            112,
            True,
        )
        form("bead", "Moon", (1.13, 0, 0), (0.27, 0.27, 0.27), (e, a, b)[i], ob)
    form("bead", "Kernel", (0, 0, 1.40), (1.18, 1.18, 1.18), a, root)
    sweep(
        "Ripple",
        lambda t: (0.75 * cos(2 * pi * t), 0.75 * sin(2 * pi * t), 0.14 * cos(12 * pi * t) + 1.4),
        0.015,
        e,
        root,
        180,
        True,
    )


def gallery(root, a, b, c, d, e):
    sculpture(root, a, b, c, d, e)
    for i in range(-3, 4):
        y = i * 2.9
        for sign in (-1, 1):
            form("cube", "Colonnade", (sign * 3.18, y, 1.60), (0.45, 0.75, 3.3), d, stage, 0.055)
            form("cube", "Light strip", (sign * 2.94, y - 0.25, 1.58), (0.018, 0.05, 3), e, stage)
        band("Vault", stage, d, 2.96, 3.2, 0.75, 0, 180, 0.45, y)
        band("Luminous rim", stage, e, 2.945, 3.2, 0.047, 0, 180, 0.015, y - 0.25)
    for y in (-13, 13):
        form("cube", "Gallery wall", (0, y, 3.2), (12, 0.25, 7), d, stage)
        form("ring", "Gallery oculus", (0, y * 0.98, 2.4), (4, 4, 1), b, stage, rot=(pi / 2, 0, 0))


def detach_floor(items, percent):
    """Remove whole low islands only, welding coincident UV seams for the test, never for export."""
    import bmesh

    meshes = [ob for ob in items if ob.type == "MESH" and ob.data.polygons]
    if not meshes:
        return
    if any(ob.data.shape_keys or ob.modifiers for ob in meshes):
        raise ValueError("只支持对静态 GLB 清除独立底座，带变形或骨骼的模型请把底座范围设为 0")
    lo = float("inf")
    hi = -lo
    for ob in meshes:
        world = ob.matrix_world
        for v in ob.data.vertices:
            z = (world @ v.co).z
            lo, hi = min(lo, z), max(hi, z)
    if hi <= lo:
        return
    limit = lo + (hi - lo) * percent / 100.0
    # None denotes a component connected to a vertex above the requested limit.
    parent = {None: None}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def locations(ob):
        world = ob.matrix_world
        for v in ob.data.vertices:
            xyz = world @ v.co
            yield tuple(round(c / (hi - lo), 6) for c in xyz) if xyz.z < limit else None

    for ob in meshes:
        ids = list(locations(ob))
        for x in ids:
            parent.setdefault(x, x)
        for edge in ob.data.edges:
            a, b = edge.vertices
            i, j = ids[a], ids[b]
            if i == j:
                continue
            x, y = find(i), find(j)
            if x is None:
                parent[y] = None
            else:
                parent[x] = y
    removed = 0
    for ob in meshes:
        trash = [i for i, x in enumerate(locations(ob)) if x is not None and find(x) is not None]
        if not trash:
            continue
        removed += len(trash)
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        bm = bmesh.new()
        try:
            bm.from_mesh(ob.data)
            bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for i in trash], context="VERTS")
            bm.to_mesh(ob.data)
            ob.data.update()
        finally:
            bm.free()
    bpy.context.view_layer.update()
    log("detached_floor", percent=percent, removed_vertices=removed)


def glb(path, parent, floor_percent=0):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, import_pack_images=True)
    items = set(bpy.data.objects) - before
    bpy.context.view_layer.update()
    if floor_percent:
        detach_floor(items, floor_percent)
    pts = [
        x.matrix_world @ Vector(k) for x in items if x.type == "MESH" and x.data.polygons for k in x.bound_box
    ]
    if not pts:
        raise ValueError("Empty GLB")
    low = Vector([min(x[i] for x in pts) for i in range(3)])
    high = Vector([max(x[i] for x in pts) for i in range(3)])
    center = (low + high) * 0.5
    center.z = low.z
    norm = empty("GLB · coordinates", parent)
    for ob in items:
        if not ob.parent:
            ob.parent = norm
        if ob.type in {"LIGHT", "CAMERA"}:
            ob.hide_render = True
    s = 2.53 / max(0.00001, max(high - low))
    norm.location = -center * s + Vector((0, 0, 0.14))
    norm.scale = (s,) * 3


def build_scene(cfg, files):
    global stage
    stage = empty("SET • studio")
    root = empty("SUBJECT • motion")
    body = empty("SUBJECT • geometry", root)
    body.scale = (cfg["scale"],) * 3
    body.location = (cfg["x"], cfg["y"], cfg["z"])
    body.rotation_euler.z = radians(cfg["yaw"])
    accent = material(
        "Satin finish", cfg["accent"], 0.34, cfg["roughness"], texture=files.get(cfg["texture"], "")
    )
    metal = material("Titanium", "#dba793", 0.84, 0.25, bump=145)
    dark = material("Shadow", "#291f28", 0.42, 0.38)
    soft = material(
        "Padded suede", "#67505b" if cfg["palette"] == "pearl" else "#283347", 0.08, 0.6, bump=110
    )
    highlight = material("Glow", cfg["accent"], 0.22, 0.2, 2.0)
    floor = material("Terrazzo", cfg["floor"], 0.14, 0.4)
    white = material("Porcelain", cfg["backdrop"], 0.06, 0.45)
    if cfg["show_stage"]:
        # Circular infinity cove keeps the horizon out of orbit and reverse shots.
        rings = [(0.01, -0.01), (4.0, -0.01), (10.0, -0.01)]
        for i in range(1, 37):
            theta = i * pi / 72
            rings.append((10 + 5 * sin(theta), 4.99 - 5 * cos(theta)))
        rings.append((15, 30))
        verts = [(r * cos(i * pi / 64), r * sin(i * pi / 64), z) for r, z in rings for i in range(128)]
        faces = [
            (k * 128 + i, (k + 1) * 128 + i, (k + 1) * 128 + (i + 1) % 128, k * 128 + (i + 1) % 128)
            for k in range(len(rings) - 1)
            for i in range(128)
        ]
        faces.append(tuple(range(128)))
        mesh("Cyclorama", verts, faces, white, stage)
        if cfg["preset"] != "gallery":
            form("disc", "Floating edge", (0, 0, 0.035), (3.95, 3.95, 0.085), floor, stage, 0.035)
            form("disc", "Dais", (0, 0, 0.092), (4.08, 4.08, 0.098), white, stage, 0.038)
            form("ring", "Edge trim", (0, 0, 0.056), (4.02, 4.02, 0.23), metal, stage)
    if cfg["preset"] == "headphones":
        headphones(body, accent, metal, dark, soft, highlight)
    elif cfg["preset"] == "gallery":
        gallery(body, accent, metal, dark, white, highlight)
    elif cfg["preset"] == "sculpture":
        sculpture(body, accent, metal, dark, soft, highlight)
    elif cfg["preset"] == "glb":
        glb(files[cfg["model"]], body, cfg.get("glb_floor_percent", 0))
    elif not cfg["props"]:
        form("cube", "Form", (0, 0, 1.02), (1.47, 1.47, 1.47), accent, body, 0.18, (0, 0.26, 0.6))
        form("ring", "Halo", (0, 0, 1.5), (2.7, 2.7, 1.7), metal, body, rot=(1.2, 0.25, -0.5))
    props = []
    for i, prop in enumerate(cfg["props"]):
        m = material("Prop " + str(i + 1), prop["color"], 0.24, 0.32)
        g = empty("Prop " + str(i + 1), body)
        g.location = prop["location"]
        g.rotation_euler = [radians(x) for x in prop["rotation"]]
        if prop["shape"] == "glb":
            glb(files[prop["model"]], g)
            g.scale = prop["size"]
        elif prop["shape"] == "arch":
            band("Arch", g, m, 0.9, 0, 0.2, 0, 180, 0.1)
            g.scale = prop["size"]
        else:
            form(
                prop["shape"],
                "Prop geometry",
                (0, 0, 0),
                prop["size"],
                m,
                g,
                0.037 if prop["shape"] == "cube" else 0,
            )
        props.append((g, prop))
    return root, props, stage


def area(name, pos, size, power, color):
    light = bpy.data.lights.new(name, "AREA")
    ob = link(bpy.data.objects.new(name, light))
    ob.location = pos
    ob.rotation_euler = (Vector((0, 0, 1.14)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    light.energy = power
    light.shape = "DISK"
    light.size = size
    light.color = rgb(color)[:3]
    return ob


def light_world(cfg, s, files):
    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = rgb(cfg["backdrop"])
    bg.inputs["Strength"].default_value = 0.45 if s["lighting"] != "low" else 0.12
    if cfg["env"]:
        tex = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
        tex.image = bpy.data.images.load(files[cfg["env"]])
        world.node_tree.links.new(tex.outputs["Color"], bg.inputs["Color"])
    k = {"soft": 1.0, "edge": 0.7, "sun": 1.45, "neon": 0.52, "low": 0.24}[s["lighting"]] * s["light_level"]
    main = area("KEY", (4, -3, 5.1), 4.6 if s["lighting"] != "sun" else 1.6, 530 * k, s["hue"])
    area("FILL", (2.4, -3.7, 2.9), 5, 150 * k, "#cae5ff")
    if cfg["preset"] != "gallery":
        wall = area("Backdrop wash", (0, 4, 3.2), 6, 1400 * k, cfg["accent"])
        wall.rotation_euler = Vector((0, 1, -0.15)).to_track_quat("-Z", "Y").to_euler()
    area("TOP", (-0.6, 1.9, 6.5), 3.4, 290 * k, "#fff9ef")
    area(
        "RIM",
        (-2, 3, 4.2),
        2.7,
        520 * s["rim"] * s["light_level"],
        cfg["accent"] if s["lighting"] == "neon" else "#ffded3",
    )
    if s["lighting"] == "neon":
        area("CYAN", (2.5, 1.6, 1.8), 2, 390, "#69dcff")
    if cfg["preset"] == "gallery":
        for y in [-6.0, 0.0, 6.0]:
            area("Vault", (-1.7, y, 4.6), 3, 420, "#ffeece")
    return main


def mix(a, b, u):
    return a + (b - a) * u


def curve(u, mode):
    if mode == "smooth":
        return u * u * (3 - 2 * u)
    if mode == "smoother":
        return u * u * u * (u * (u * 6 - 15) + 10)
    if mode == "ease_in":
        return u * u
    if mode == "ease_out":
        return (2 - u) * u
    return u


def trail(pts, u):
    if len(pts) == 1:
        return Vector(pts[0])
    end = len(pts) - 1
    i = min(int(u * end), end - 1)
    t = u * end - i
    a, b, c, d = [Vector(pts[max(0, min(j, end))]) for j in range(i - 1, i + 3)]
    if end == 1:
        return mix(b, c, t)
    return 0.5 * (
        (2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (-a + 3 * b - 3 * c + d) * t * t * t
    )


def sample_keys(points, name, frame, default):
    seq = [(p["f"], p[name]) for p in points if name in p]
    if not seq:
        return default
    if isinstance(seq[0][1], list):
        seq = [(k, Vector(v)) for k, v in seq]
    if frame <= seq[0][0]:
        return seq[0][1]
    for (f, a), (g, b) in zip(seq, seq[1:]):
        if frame <= g:
            return mix(a, b, (frame - f) / (g - f))
    return seq[-1][1]


def animate(scene, s, root, props, key):
    data = bpy.data.cameras.new("Cinema")
    cam = link(bpy.data.objects.new("Camera • " + s["id"], data))
    scene.camera = cam
    cam.rotation_mode = "QUATERNION"
    data.sensor_width = 36
    data.sensor_fit = "HORIZONTAL"
    data.shift_x = s["shift"]
    data.shift_y = s["shift_y"]
    data.clip_start = 0.015
    data.clip_end = 500
    if s["aperture"] > 0.01:
        data.dof.use_dof = True
        data.dof.aperture_fstop = s["aperture"]
    warnings = []
    last_pose = None
    for f in range(s["frames"]):
        denom = s["frames"] - s["hold"] - 1
        phase = s.get("curve_end", 1.0)
        t = curve(min(1.0, f / denom) * phase, s["ease"]) / curve(phase, s["ease"]) if denom else 0.0
        u = 0 if s["move"] == "still" else t

        def val(k):
            return sample_keys(s["keys"], k, min(f, denom), mix(s[k], s["end_" + k], u))

        az = radians(val("az"))
        el = radians(val("elevation"))
        dist = val("distance")
        target = Vector((0, 0, val("target")))
        pos = target + Vector((dist * sin(az) * cos(el), -dist * cos(az) * cos(el), dist * sin(el)))
        if s["move"] == "path":
            pos = trail(s["rail"], u)
            target = trail(s["aim"], u)
        if (target - pos).length < 0.01:
            raise ValueError("Camera position equals target")
        if pos.z < 0.02 or (job["scene"]["preset"] == "gallery" and abs(pos.x) > 2.91):
            warnings.append({"frame": f, "type": "camera_boundary"})
        cam.location = pos
        cam.rotation_quaternion = (target - pos).to_track_quat("-Z", "Y") @ Euler(
            (0, 0, radians(val("roll")))
        ).to_quaternion()
        data.lens = val("lens")
        if last_pose:
            origin, q0, lens = last_pose
            if cam.rotation_quaternion.dot(q0) < 0:
                cam.rotation_quaternion.negate()
            rotation = math.degrees(q0.rotation_difference(cam.rotation_quaternion).angle)
            relative = (pos - origin).length / max(0.1, (pos - target).length)
            if rotation > 25 or relative > 0.35 or abs(math.log(data.lens / lens)) > 0.28:
                warnings.append(
                    dict(
                        frame=f,
                        type="camera_step",
                        degrees=round(rotation, 1),
                        relative=round(relative, 3),
                        zoom=round(data.lens / lens, 2),
                    )
                )
        last_pose = pos.copy(), cam.rotation_quaternion.copy(), data.lens
        data.dof.focus_distance = max(0.01, (pos - target).length + val("focus"))
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_quaternion", frame=f)
        data.keyframe_insert(data_path="lens", frame=f)
        if data.dof.use_dof:
            data.dof.keyframe_insert(data_path="focus_distance", frame=f)

        def pose(ob, track, location, rotation, scale):
            ob.location = sample_keys(track, "location", f, location)
            ob.rotation_euler = [radians(a) for a in sample_keys(track, "rotation", f, rotation)]
            ob.scale = Vector(scale) * sample_keys(track, "scale", f, 1.0)
            for k in ("location", "rotation_euler", "scale"):
                ob.keyframe_insert(data_path=k, frame=f)

        pose(
            root,
            s["object_track"],
            (0, 0, mix(s["lift"], s["lift_end"], t)),
            (0, 0, mix(s["spin"], s["spin_end"], t)),
            (1, 1, 1),
        )
        for g, desc in props:
            if desc.get("track"):
                pose(
                    g,
                    desc["track"],
                    desc["location"],
                    desc["rotation"],
                    desc["size"] if desc["shape"] in ("arch", "glb") else (1, 1, 1),
                )
        a = radians(mix(s["light_angle"], s["end_light_angle"], t))
        key.location = (sin(a) * 4, -cos(a) * 4, 5.1)
        key.rotation_euler = (Vector((0, 0, 1.14)) - key.location).to_track_quat("-Z", "Y").to_euler()
        key.keyframe_insert(data_path="location", frame=f)
        key.keyframe_insert(data_path="rotation_euler", frame=f)
    return warnings


def engine_setup(scene, j):
    r = scene.render
    # Blender stamps the full scene.blend path in both PNG and EXR even with
    # visible overlays disabled. Keep it out of references and control passes.
    r.use_stamp_filename = False
    r.resolution_x = j["w"]
    r.resolution_y = j["h"]
    r.resolution_percentage = 100
    r.fps = j["fps"]
    r.fps_base = 1
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 14
    r.image_settings.color_depth = "8"
    r.use_file_extension = True
    r.use_persistent_data = True
    r.threads_mode = "FIXED"
    r.threads = 12
    scene.view_settings.view_transform = j["scene"]["color"]
    device = "CPU"
    if j["engine"] == "eevee":
        r.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version < (5, 0, 0) else "BLENDER_EEVEE"
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = j["samples"]
        device = "EEVEE"
    else:
        r.engine = "CYCLES"
        scene.cycles.samples = j["samples"]
        scene.cycles.seed = j["scene"]["seed"]
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.use_denoising = j["samples"] >= 2
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.055 if j["samples"] <= 8 else 0.022
        scene.cycles.device = "CPU"
        if j["device"] != "CPU":
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for backend in ["OPTIX", "CUDA", "HIP", "METAL"] if j["device"] == "AUTO" else [j["device"]]:
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    cards = [d for d in prefs.devices if d.type == backend]
                    if not cards:
                        continue
                    for d in prefs.devices:
                        d.use = d == cards[0]
                    device = backend
                    scene.cycles.device = "GPU"
                    if backend == "OPTIX":
                        scene.cycles.denoiser = "OPTIX"
                    break
                except (TypeError, ValueError, RuntimeError):
                    continue
            if j["device"] != "AUTO" and device == "CPU":
                raise RuntimeError("Requested GPU unavailable: " + j["device"])
    log("engine", device=device, version=bpy.app.version_string)


def prepare_portable_blend(scene):
    """Keep a packed scene usable when opened on another machine."""
    scene.render.use_stamp_filename = False
    scene.render.filepath = "//frames/"
    # RNA writes a NUL terminator but can keep the rest of a previous path
    # in its fixed buffer. Reset the entire field before writing a shorter path.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params is not None:
                    space.params.directory = b"." * 1023
                    space.params.directory = b"//"
    # The packed data and its image datablock have independent paths. Change
    # both without reloading the image, converting it, or touching the source.
    for index, image in enumerate(bpy.data.images):
        if not image.packed_files:
            continue
        suffix = {
            "JPEG": "jpg",
            "OPEN_EXR": "exr",
            "HDR": "hdr",
            "TIFF": "tif",
            "JPEG2000": "jp2",
            "TARGA": "tga",
            "TARGA_RAW": "tga",
        }.get(image.file_format, image.file_format.lower() or "png")
        target = f"//textures/image-{index + 1:03d}.{suffix}"
        image.filepath_raw = "." * 1023
        image.filepath_raw = target
        for slot, packed in enumerate(image.packed_files):
            packed.filepath = "." * 1023
            packed.filepath = target if slot == 0 else f"//textures/image-{index + 1:03d}-{slot}.{suffix}"


def render_frames(j, stage):
    base = Path(j["dest"])
    out = base / "frames"
    out.mkdir(exist_ok=True)
    if j.get("save_blend"):
        bpy.ops.file.pack_all()
        prepare_portable_blend(scene)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(base / "scene.blend"), compress=True, relative_remap=False)
        log("saved")
    if j.get("glb"):
        bpy.ops.object.select_all(action="DESELECT")
        for ob in bpy.data.objects:
            if ob.name.startswith("SUBJECT • motion"):
                for child in ob.children_recursive:
                    child.select_set(True)
        bpy.ops.export_scene.gltf(
            filepath=str(base / "subject.glb"),
            export_format="GLB",
            use_selection=True,
            export_animations=False,
            export_apply=True,
        )
    if j["frames"]:
        # A single animation call retains the scene and GPU acceleration structures.
        def posted(sc, *args):
            log("frame", frame=sc.frame_current)

        bpy.app.handlers.render_write.append(posted)
        scene.render.filepath = str(out / "######")
        runs = []
        for i in sorted(j["frames"]):
            if runs and runs[-1][1] + 1 == i:
                runs[-1][1] = i
            else:
                runs.append([i, i])
        for first, last in runs:
            scene.frame_start = first
            scene.frame_end = last
            bpy.ops.render.render(animation=True)
        bpy.app.handlers.render_write.remove(posted)
    if not j["controls"]:
        return
    # Pure geometry passes, no backdrop or lens blur. Store a lossless float multilayer EXR.
    for ob in stage.children_recursive:
        ob.hide_render = True
    scene.camera.data.dof.use_dof = False
    scene.render.film_transparent = True
    # Blender 5 filters the format list by media type and defaults to multipart.
    # Keep a single interleaved scanline file for the NumPy pass reader.
    fmt = scene.render.image_settings
    if hasattr(fmt, "media_type") and "MULTI_LAYER_IMAGE" in fmt.bl_rna.properties["media_type"].enum_items:
        fmt.media_type = "MULTI_LAYER_IMAGE"
    scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    if hasattr(fmt, "use_exr_interleave"):
        fmt.use_exr_interleave = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "32"
    scene.render.image_settings.exr_codec = "NONE"
    layer = bpy.context.view_layer
    layer.use_pass_z = True
    layer.use_pass_normal = True
    if hasattr(scene.render, "use_motion_blur"):
        scene.render.use_motion_blur = False
    layer.use_pass_vector = True
    # Rebuild Cycles' motion buffers when switching from colour to geometry.
    if bpy.app.version >= (5, 0, 0):
        scene.render.use_persistent_data = False
    scene.frame_start = 0
    scene.frame_end = j["shot"]["frames"] - 1
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = 1
        scene.cycles.use_denoising = False
    for i in sorted(j["controls"]):
        scene.frame_set(i)
        scene.render.filepath = str(base / "passes" / f"{i:06d}.exr")
        bpy.ops.render.render(write_still=True)
        log("control", frame=i)


job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text("utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
s = job["shot"]
scene.frame_start = 0
scene.frame_end = s["frames"] - 1
scene.frame_set(0)
engine_setup(scene, job)
root, props, stage = build_scene(job["scene"], job["files"])
keylight = light_world(job["scene"], s, job["files"])
warnings = animate(scene, s, root, props, keylight)
scene.frame_set(0)
for area_block in bpy.context.screen.areas if bpy.context.screen else []:
    if area_block.type == "VIEW_3D":
        area_block.spaces.active.region_3d.view_perspective = "CAMERA"
log("warnings", count=len(warnings), first=warnings[:10])
render_frames(job, stage)
log("done")
