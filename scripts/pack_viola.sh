#!/bin/bash
# v2.20 Pack Viola's raw export (blender/build_viola.py) for the web, without changing the model:
# meshopt compression, 16-bit positions and UVs (sub-millimetre / sub-texel), 12-bit normals,
# no simplification (-si is never passed), textures copied as they are.
set -e
cd "$(dirname "$0")/.."
npx --yes gltfpack@1.3.0 -i blender/work/viola_raw.glb -o assets/models/ghost_viola.glb \
  -cc -kn -km -ke -vp 16 -vt 16 -vn 12
ls -la assets/models/ghost_viola.glb
