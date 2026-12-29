"""Run with blender -b --factory-startup --python-exit-code 1 -P this_file -- OUTPUT_DIR."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

root = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
expected = json.loads((root / 'report.json').read_text())['topology']
for ext in ('obj', 'glb'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = bpy.ops.wm.obj_import if ext == 'obj' else bpy.ops.import_scene.gltf
    importer(filepath=str(root / ('mesh.' + ext)))
    meshes = [obj.data for obj in bpy.context.scene.objects if obj.type == 'MESH']
    if len(meshes) != 1 or meshes[0].validate() or len(meshes[0].polygons) != expected['faces']:
        raise RuntimeError(f'Invalid {ext} import')
    obj = next(obj for obj in bpy.context.scene.objects if obj.type == 'MESH')
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
    bounds = tuple(max(axis) - min(axis) for axis in zip(*points))
    if ext == 'obj':
        reference = bounds
    elif any(abs(a - b) > 1e-5 for a, b in zip(bounds, reference)):
        raise RuntimeError('OBJ and GLB world-space dimensions differ')
    print(ext, len(meshes[0].vertices), len(meshes[0].polygons), bounds)
