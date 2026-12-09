"""Run inside Blender (background) on one .blend: wire its materials to the textures and colours Unity's materials use (the plan
comes from wire_textures_plan.py), show textures in the Solid viewport, save in place.
    blender -b --factory-startup X.blend --python wire_textures_blender.py -- <plan.json> <the .blend's path as in the plan>
Beside a texture named <stem>_BaseColor.jpg it also wires <stem>_Normal.png (Normal Map node) and <stem>_Mask.png (an
HDRP-style mask: R metallic, A smoothness -> roughness) if they exist. Needs: Blender 3.6+. Prints "KITTEX <key> <what>".
"""
import json
import os
import sys

import bpy

plan_path, key = sys.argv[sys.argv.index("--") + 1:][:2]
plan = {k.replace("\\", "/"): v for k, v in json.load(open(plan_path)).items()}.get(key.replace("\\", "/"), {})
here = os.path.dirname(bpy.data.filepath)
stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
beside = stem + "_BaseColor.jpg"
done = []

for mat in bpy.data.materials:
    if mat.users == 0:
        continue
    entry = plan.get(mat.name, {})
    tex = entry.get("tex")
    if tex is None and not plan and os.path.exists(os.path.join(here, beside)):
        tex = beside  # no plan entry: the one texture beside the model, named <model>_BaseColor.jpg
    color = entry.get("color")
    if tex is None and color is None:
        continue
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None) or nodes.new("ShaderNodeOutputMaterial")
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    base = bsdf.inputs["Base Color"]
    if tex is not None:
        node = next((n for n in nodes if n.type == "TEX_IMAGE" and n.label == "kit_base"), None) or nodes.new("ShaderNodeTexImage")
        node.label = "kit_base"
        node.location = (bsdf.location.x - 320, bsdf.location.y)
        path = os.path.normpath(os.path.join(here, tex))
        img = next((i for i in bpy.data.images if os.path.normpath(bpy.path.abspath(i.filepath)) == path), None) or bpy.data.images.load(path)
        img.filepath = bpy.path.relpath(path)
        node.image = img
        links.new(node.outputs["Color"], base)
        mat.diffuse_color = (1, 1, 1, 1)
        done.append(f"{mat.name}<-{tex}")
        # Its normal and mask maps beside the colour (a flat placeholder works till a real one is written over it): the
        # normal through a Normal Map node, the mask's R as metallic and 1 - A as roughness (HDRP's mask).
        stem = path[: -len("_BaseColor.jpg")] if path.endswith("_BaseColor.jpg") else None

        def image_node(label, file, x, y):
            n = next((m for m in nodes if m.type == "TEX_IMAGE" and m.label == label), None) or nodes.new("ShaderNodeTexImage")
            n.label = label
            n.location = (x, y)
            im = next((i for i in bpy.data.images if os.path.normpath(bpy.path.abspath(i.filepath)) == os.path.normpath(file)), None) or bpy.data.images.load(file)
            im.filepath = bpy.path.relpath(file)
            im.colorspace_settings.name = "Non-Color"
            n.image = im
            return n

        def node_of(kind, label, x, y):
            n = next((m for m in nodes if m.bl_idname == kind and m.label == label), None) or nodes.new(kind)
            n.label = label
            n.location = (x, y)
            return n

        if stem and os.path.exists(stem + "_Normal.png"):
            img_n = image_node("kit_normal", stem + "_Normal.png", bsdf.location.x - 620, bsdf.location.y - 320)
            nmap = node_of("ShaderNodeNormalMap", "kit_normalmap", bsdf.location.x - 300, bsdf.location.y - 320)
            links.new(img_n.outputs["Color"], nmap.inputs["Color"])
            links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
            done.append("normal")
        if stem and os.path.exists(stem + "_Mask.png"):
            img_m = image_node("kit_mask", stem + "_Mask.png", bsdf.location.x - 620, bsdf.location.y - 620)
            split = node_of("ShaderNodeSeparateColor", "kit_mask_split", bsdf.location.x - 300, bsdf.location.y - 560)
            invert = node_of("ShaderNodeMath", "kit_smooth_to_rough", bsdf.location.x - 300, bsdf.location.y - 720)
            invert.operation = "SUBTRACT"
            invert.inputs[0].default_value = 1.0
            links.new(img_m.outputs["Color"], split.inputs["Color"])
            links.new(split.outputs["Red"], bsdf.inputs["Metallic"])
            links.new(img_m.outputs["Alpha"], invert.inputs[1])
            links.new(invert.outputs["Value"], bsdf.inputs["Roughness"])
            done.append("mask")
    else:
        rgba = (color[0], color[1], color[2], 1.0)
        base.default_value = rgba
        mat.diffuse_color = rgba
        done.append(f"{mat.name}=colour")

# The Solid view shows each material's texture (light on the GPU; Material Preview works too).
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.color_type = "TEXTURE"

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile(compress=True)
print("KITTEX", key, "; ".join(done) if done else "nothing")
