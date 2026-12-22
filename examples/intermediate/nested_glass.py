"""Turn the demo scene's solid glass sphere into a shell with liquid inside, and save a copy.

    blender -b out/demo.blend --python-exit-code 1 --python examples/intermediate/nested_glass.py -- \
        --out out/nested.blend

A ray through the middle now crosses six glass or liquid surfaces (outer wall, inner wall, liquid
in, liquid out, inner wall, outer wall), which is the situation of a filled bottle and the one in
which too few transmission bounces show.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bmesh
import bpy


def shell(source, name: str, radius: float, material, *, flip: bool = False):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = name
    bpy.context.scene.collection.objects.link(obj)
    obj.scale = (radius, radius, radius)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    if flip:  # inward normals mark the inside face of a wall
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        bmesh.ops.reverse_faces(mesh, faces=mesh.faces)
        mesh.to_mesh(obj.data)
        mesh.free()
    return obj


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Give the glass sphere a wall and a liquid core.")
    parser.add_argument("--out", required=True, help="path of the .blend copy to write")
    args = parser.parse_args(argv)

    outer = bpy.data.objects["sphere_glass"]
    glass = outer.data.materials[0]
    liquid = glass.copy()
    liquid.name = "liquid"
    node = liquid.node_tree.nodes["Principled BSDF"]
    node.inputs["Base Color"].default_value = (0.85, 0.45, 0.10, 1.0)
    node.inputs["IOR"].default_value = 1.33
    shell(outer, "inner_wall", 0.90, glass, flip=True)
    shell(outer, "liquid_core", 0.82, liquid)

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), copy=True, compress=True)
    print(f"written: {out.name}")


if __name__ == "__main__":
    main()
