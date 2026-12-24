"""Cut the phone model down to what the home page draws.

The file as exported holds two phones, texture coordinates for surfaces that
have no texture, and a picture for the screen, which the page replaces with a
live one. All of it was downloaded, unpacked and thrown away by every visitor.

    python -m scripts.slim_model exported.glb app/static/models/galaxy-s26.glb

The shape, the materials and every vertex of the phone that is kept are
untouched. Run it again on a fresh export; running it on its own output
changes nothing.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path


def read(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    size = struct.unpack("<I", raw[12:16])[0]
    return json.loads(raw[20 : 20 + size]), raw[20 + size + 8 :]


def slim(doc: dict, blob: bytes) -> tuple[dict, bytes]:
    scene = doc["scenes"][doc.get("scene", 0)]
    keep_root = scene["nodes"][0]

    # The nodes of the first phone, in order, and nothing else.
    order: list[int] = []

    def walk(i: int) -> None:
        order.append(i)
        for child in doc["nodes"][i].get("children", []):
            walk(child)

    walk(keep_root)
    node_at = {old: new for new, old in enumerate(order)}

    # The page swaps the screen's own picture out, so it need not travel.
    for material in doc["materials"]:
        if material.get("name", "").lower() == "screen":
            material["pbrMetallicRoughness"].pop("baseColorTexture", None)

    def textured(index: int) -> bool:
        return "Texture" in json.dumps(doc["materials"][index])

    out = bytearray()
    views: list[dict] = []
    accessors: list[dict] = []
    accessor_at: dict[int, int] = {}

    def copy_view(index: int) -> int:
        view = dict(doc["bufferViews"][index])
        start = view.get("byteOffset", 0)
        out.extend(b"\0" * (-len(out) % 4))
        view["byteOffset"] = len(out)
        out.extend(blob[start : start + view["byteLength"]])
        views.append(view)
        return len(views) - 1

    def copy_accessor(index: int) -> int:
        if index not in accessor_at:
            accessor = dict(doc["accessors"][index])
            accessor["bufferView"] = copy_view(accessor["bufferView"])
            accessors.append(accessor)
            accessor_at[index] = len(accessors) - 1
        return accessor_at[index]

    nodes, meshes = [], []
    for old in order:
        node = dict(doc["nodes"][old])
        if "children" in node:
            node["children"] = [node_at[c] for c in node["children"]]
        if "mesh" in node:
            mesh = json.loads(json.dumps(doc["meshes"][node["mesh"]]))
            for part in mesh["primitives"]:
                part["attributes"] = {
                    name: copy_accessor(i)
                    for name, i in part["attributes"].items()
                    if not name.startswith("TEXCOORD") or textured(part["material"])
                }
                part["indices"] = copy_accessor(part["indices"])
            meshes.append(mesh)
            node["mesh"] = len(meshes) - 1
        nodes.append(node)

    # Only the pictures something still points at.
    images, textures = [], []
    for material in doc["materials"]:
        slot = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if slot:
            texture = dict(doc["textures"][slot["index"]])
            image = dict(doc["images"][texture["source"]])
            image["bufferView"] = copy_view(image["bufferView"])
            images.append(image)
            texture["source"] = len(images) - 1
            textures.append(texture)
            slot["index"] = len(textures) - 1

    doc = {
        **doc,
        "scenes": [{**scene, "nodes": [node_at[keep_root]]}],
        "nodes": nodes, "meshes": meshes, "accessors": accessors,
        "bufferViews": views, "images": images, "textures": textures,
        "buffers": [{"byteLength": len(out)}],
    }
    return doc, bytes(out)


def write(path: Path, doc: dict, blob: bytes) -> None:
    head = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    head += b" " * (-len(head) % 4)
    blob += b"\0" * (-len(blob) % 4)
    path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(head) + 8 + len(blob))
        + struct.pack("<I4s", len(head), b"JSON") + head
        + struct.pack("<I4s", len(blob), b"BIN\0") + blob
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, target = map(Path, sys.argv[1:])
    write(target, *slim(*read(source)))
    print(f"{source.stat().st_size:,} -> {target.stat().st_size:,} bytes")
