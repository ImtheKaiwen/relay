"""Convert a LOCAL COPY of the rigged Veyron .blend into Relay's local vehicle format.

    blender -b --factory-startup --disable-autoexec <copy>/source/bugatti.blend \
        -P scripts/vehicle/convert_bugatti.py -- <copy>/textures <out-dir>

Writes `vehicle.glb` and `vehicle.json` to <out-dir>. The .blend is never saved; run it on a copy.

The model's redistribution rights are NOT verified (documents/WP05D1_3D_FOUNDATION_REPORT.md):
the output must stay on this machine (use `.local/vehicle/`, which git ignores). Do not commit,
package or publish it. This script itself contains no model data.

What it does: relinks the textures that exist, drops the driving rig and its widgets, gives the
parts stable names, replaces the 50 flat materials with a small physically based set (monochrome
paint), keeps every lamp as its own material, centres the car on the ground and exports GLB
without Draco or any other compression that would need a WebAssembly decoder.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

textures_dir = Path(sys.argv[sys.argv.index("--") + 1])
out_dir = Path(sys.argv[sys.argv.index("--") + 2])
out_dir.mkdir(parents=True, exist_ok=True)

PARTS = {
    "buDEF-Body": "body",
    "door_lf_ok": "door_front_left",
    "door_rf_ok": "door_front_right",
    "bonnet_ok": "front_lid",
    "buDEF- Wheel.Ft.L": "wheel_front_left",
    "buDEF- Wheel.Ft.R": "wheel_front_right",
    "buDEF- Wheel.Bk.L": "wheel_rear_left",
    "buDEF- Wheel.Bk.R": "wheel_rear_right",
    "buDEF- WheelBrake.Ft.L": "brake_front_left",
    "buDEF- WheelBrake.Ft.R": "brake_front_right",
    "buDEF- WheelBrake.Bk.L": "brake_rear_left",
    "buDEF- WheelBrake.Bk.R": "brake_rear_right",
}

# name -> (base colour RGBA, metallic, roughness, texture file or None, extra)
MATERIALS: dict[str, tuple[tuple[float, float, float, float], float, float, str | None, dict]] = {
    "paint_primary": ((0.012, 0.012, 0.012, 1), 0.55, 0.22, None, {"coat": 1.0}),
    "paint_secondary": ((0.42, 0.42, 0.42, 1), 0.9, 0.28, None, {"coat": 0.6}),
    "trim_black": ((0.015, 0.015, 0.015, 1), 0.1, 0.55, None, {}),
    "trim_metal": ((0.55, 0.55, 0.55, 1), 1.0, 0.25, None, {}),
    "carbon": ((0.03, 0.03, 0.03, 1), 0.4, 0.4, None, {}),
    "grille": ((0.02, 0.02, 0.02, 1), 0.7, 0.45, None, {}),
    "glass": ((0.05, 0.05, 0.05, 0.32), 0.0, 0.04, None, {"blend": True}),
    "interior_leather": ((1, 1, 1, 1), 0.0, 0.75, "7.png", {}),
    "interior_carpet": ((1, 1, 1, 1), 0.0, 0.95, "9.png", {}),
    "interior_dark": ((0.02, 0.02, 0.02, 1), 0.0, 0.8, None, {}),
    "console": ((1, 1, 1, 1), 0.2, 0.5, "4.png", {}),
    "rear_detail": ((1, 1, 1, 1), 0.1, 0.35, "1.png", {}),
    "tyre": ((0.012, 0.012, 0.012, 1), 0.0, 0.9, None, {}),
    "rim": ((1, 1, 1, 1), 0.8, 0.3, "wheel.png", {}),
    "brake_disc": ((1, 1, 1, 1), 0.85, 0.35, "brakedisc_s.png", {}),
    "caliper": ((0.2, 0.2, 0.2, 1), 0.7, 0.35, None, {}),
    "plate": ((0.6, 0.6, 0.6, 1), 0.1, 0.5, None, {}),
    # Lamps: one material per lamp group, unlit by default; later work drives their emission.
    "lamp_headlight_left": ((0.7, 0.7, 0.7, 1), 0.3, 0.08, None, {}),
    "lamp_headlight_right": ((0.7, 0.7, 0.7, 1), 0.3, 0.08, None, {}),
    "lamp_tail_left": ((0.09, 0.012, 0.012, 1), 0.2, 0.1, None, {}),
    "lamp_tail_right": ((0.09, 0.012, 0.012, 1), 0.2, 0.1, None, {}),
    "lamp_brake": ((0.09, 0.012, 0.012, 1), 0.2, 0.1, None, {}),
    "lamp_indicator_left": ((0.35, 0.35, 0.35, 1), 0.2, 0.15, None, {}),
    "lamp_indicator_right": ((0.35, 0.35, 0.35, 1), 0.2, 0.15, None, {}),
    "lamp_reverse": ((0.55, 0.55, 0.55, 1), 0.2, 0.1, None, {}),
    "lamp_fog": ((0.55, 0.55, 0.55, 1), 0.2, 0.1, None, {}),
}

# Original material name (prefix) -> new material.
REMAP = [
    ("primary", "paint_primary"),
    ("secondary", "paint_secondary"),
    ("glass", "glass"),
    ("left front light", "lamp_headlight_left"),
    ("right front light", "lamp_headlight_right"),
    ("left rear light", "lamp_tail_left"),
    ("right rear light", "lamp_tail_right"),
    ("breaklight", "lamp_brake"),
    ("indicator lf", "lamp_indicator_left"),
    ("indicator lm", "lamp_indicator_left"),
    ("indicator lr", "lamp_indicator_left"),
    ("indicator r", "lamp_indicator_right"),
    ("revlight", "lamp_reverse"),
    ("foglight", "lamp_fog"),
    ("movspoiler3", "carbon"),
    ("movspoiler", "trim_black"),
    ("bump_rear_ok.6", "trim_black"),
    ("bump_rear_ok", "plate"),
    ("chassis.15", "console"),
    ("chassis.16", "interior_dark"),
    ("chassis.17", "interior_leather"),
    ("chassis.18", "trim_black"),
    ("chassis.19", "interior_dark"),
    ("chassis.1", "trim_black"),
    ("chassis.20", "interior_dark"),
    ("chassis.21", "interior_carpet"),
    ("chassis.22", "interior_dark"),
    ("chassis.23", "trim_metal"),
    ("chassis.28", "trim_metal"),
    ("chassis.2", "trim_metal"),
    ("chassis.30", "trim_metal"),
    ("chassis.31", "trim_black"),
    ("chassis.4", "grille"),
    ("chassis.5", "carbon"),
    ("chassis.6", "rear_detail"),
    ("chassis_vlo", "interior_dark"),
    ("hub_", "caliper"),
]
WHEEL = {"0": "tyre", "1": "rim", "2": "brake_disc"}


def category(name: str) -> str:
    base = name.lower()
    if base.startswith("wheel_"):
        return WHEEL.get(base.split(".")[-1], "tyre")
    exact = base.split(" ")[0]
    for prefix, target in REMAP:
        # "chassis.1" must not swallow "chassis.15": numbered names match exactly.
        if prefix.startswith("chassis."):
            if exact == prefix:
                return target
        elif base.startswith(prefix):
            return target
    return "trim_black"


def build_material(name: str, used_textures: list[str]) -> bpy.types.Material:
    colour, metallic, roughness, texture, extra = MATERIALS[name]
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = colour
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Alpha"].default_value = colour[3]
    if "coat" in extra and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = extra["coat"]
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    if extra.get("blend") and hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    material.use_backface_culling = False
    path = textures_dir / texture if texture else None
    if path and path.is_file():
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(path), check_existing=True)
        node.image.pack()
        tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        used_textures.append(texture)
    return material


meshes = [bpy.data.objects[name] for name in PARTS]
world = {o.name: o.matrix_world.copy() for o in meshes}
for obj in meshes:
    obj.constraints.clear()
    obj.parent = None
    obj.matrix_world = world[obj.name]
    obj.hide_set(False)
    obj.hide_viewport = False
for obj in list(bpy.data.objects):
    if obj not in meshes:
        bpy.data.objects.remove(obj, do_unlink=True)

used_textures: list[str] = []
built: dict[str, bpy.types.Material] = {}
mapping: dict[str, str] = {}
for obj in meshes:
    for slot in obj.material_slots:
        original = slot.material.name if slot.material else ""
        target = category(original)
        mapping[original] = target
        if target not in built:
            built[target] = build_material(target, used_textures)
        slot.link = "DATA"
        slot.material = built[target]
    # Join slots that now share a material, so each part has one primitive per material.
    names = [slot.material.name for slot in obj.material_slots]
    first = {name: names.index(name) for name in names}
    for polygon in obj.data.polygons:
        polygon.material_index = first[names[polygon.material_index]]
    obj.name = PARTS[obj.name]
    obj.data.name = obj.name

# Centre on the ground: wheels touch z = 0 (Blender is Z up; glTF export turns it into Y up).
corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
low = Vector(min(c[i] for c in corners) for i in range(3))
high = Vector(max(c[i] for c in corners) for i in range(3))
shift = Vector((-(low.x + high.x) / 2, -(low.y + high.y) / 2, -low.z))
root = bpy.data.objects.new("vehicle_root", None)
bpy.context.scene.collection.objects.link(root)
for obj in meshes:
    matrix = obj.matrix_world.copy()
    matrix.translation += shift
    obj.parent = root
    obj.matrix_world = matrix

bpy.ops.export_scene.gltf(
    filepath=str(out_dir / "vehicle.glb"),
    export_format="GLB",
    export_yup=True,
    export_apply=False,
    export_animations=False,
    export_skins=False,
    export_morph=False,
    export_cameras=False,
    export_lights=False,
    export_draco_mesh_compression_enable=False,
    export_image_format="AUTO",
)

size = high - low
# Semantic parts -> this model's nodes. Another car only needs another manifest.
# Axes are in the glTF frame (Y up, the car's nose towards +Z, its left towards +X); a positive
# angle about `axis` opens the part. WP-05D.2 uses these; nothing moves them yet.
manifest = {
    "schema": 1,
    "id": "local-hypercar",
    "name": "Yerel araç modeli",
    "model": "vehicle.glb",
    "dimensions": {"length": round(size.y, 3), "width": round(size.x, 3), "height": round(size.z, 3)},
    "front": "+z",
    "credit": {
        "author": "NoObStUfFs",
        "source": "https://sketchfab.com/3d-models/bugatti-veyron-fully-rigged-5ca18dc84d074655966a6fe7165aa157",
        "license": "CC BY 4.0 (yükleyenin beyanı)",
        "rights": "unverified",
    },
    "parts": {
        "door.front_left": {"node": "door_front_left", "kind": "hinge", "axis": [0, -1, 0], "openAngle": 1.05},
        "door.front_right": {"node": "door_front_right", "kind": "hinge", "axis": [0, 1, 0], "openAngle": 1.05},
        "hood": {"node": "front_lid", "kind": "hinge", "axis": [-1, 0, 0], "openAngle": 0.8},
        "wheel.front_left": {"node": "wheel_front_left", "kind": "spin", "axis": [1, 0, 0]},
        "wheel.front_right": {"node": "wheel_front_right", "kind": "spin", "axis": [1, 0, 0]},
        "wheel.rear_left": {"node": "wheel_rear_left", "kind": "spin", "axis": [1, 0, 0]},
        "wheel.rear_right": {"node": "wheel_rear_right", "kind": "spin", "axis": [1, 0, 0]},
    },
    "lamps": {
        "headlights": ["lamp_headlight_left", "lamp_headlight_right"],
        "tail": ["lamp_tail_left", "lamp_tail_right"],
        "brake": ["lamp_brake"],
        "indicator.left": ["lamp_indicator_left"],
        "indicator.right": ["lamp_indicator_right"],
        "reverse": ["lamp_reverse"],
        "fog": ["lamp_fog"],
    },
    "unsupported": ["window", "trunk", "engine_cover", "spoiler", "steering_wheel"],
}
(out_dir / "vehicle.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
(out_dir / "conversion.json").write_text(
    json.dumps({"material_map": mapping, "textures_used": sorted(set(used_textures))}, indent=1), encoding="utf-8"
)
print("EXPORTED", (out_dir / "vehicle.glb").stat().st_size, "bytes;", len(built), "materials;", sorted(set(used_textures)))
