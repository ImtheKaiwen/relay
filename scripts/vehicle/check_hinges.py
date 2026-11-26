"""Check the manifest's hinge axes against the GLB geometry (no rendering, no extra packages).

    python scripts/vehicle/check_hinges.py <dir with vehicle.glb and vehicle.json>

Each hinged part is rotated by its `openAngle` about `axis` around its node's origin, as the
manifest defines it. A door must swing away from the car's middle, a front lid must rise.
"""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path


def quat_rotate(q: list[float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + y * tz - z * ty, vy + w * ty + z * tx - x * tz, vz + w * tz + x * ty - y * tx)


def axis_angle(axis: list[float], angle: float) -> list[float]:
    length = math.hypot(*axis)
    s = math.sin(angle / 2) / length
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2)]


def main(directory: Path) -> int:
    data = (directory / "vehicle.glb").read_bytes()
    json_length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + json_length])
    binary = 20 + json_length + 8
    manifest = json.loads((directory / "vehicle.json").read_text(encoding="utf-8"))
    nodes = {node.get("name"): node for node in gltf["nodes"]}
    failed = 0
    for part_id, part in manifest["parts"].items():
        if part["kind"] != "hinge":
            continue
        node = nodes[part["node"]]
        origin = node.get("translation", [0, 0, 0])
        rotation = node.get("rotation", [0, 0, 0, 1])
        points = []
        for primitive in gltf["meshes"][node["mesh"]]["primitives"]:
            accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
            view = gltf["bufferViews"][accessor["bufferView"]]
            stride = view.get("byteStride", 12)
            start = binary + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
            for i in range(accessor["count"]):
                points.append(quat_rotate(rotation, struct.unpack_from("<fff", data, start + i * stride)))
        turn = axis_angle(part["axis"], part["openAngle"])
        opened = [quat_rotate(turn, p) for p in points]
        before = [sum(p[i] for p in points) / len(points) + origin[i] for i in range(3)]
        after = [sum(p[i] for p in opened) / len(opened) + origin[i] for i in range(3)]
        if part_id.startswith("door"):
            ok = abs(after[0]) > abs(before[0]) + 0.2
            measure = f"distance from the middle {abs(before[0]):.2f} -> {abs(after[0]):.2f} m"
        else:
            ok = after[1] > before[1] + 0.1
            measure = f"height {before[1]:.2f} -> {after[1]:.2f} m"
        failed += not ok
        print(("OK  " if ok else "BAD ") + f"{part_id:18} {measure}")
    return failed


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
