#!/usr/bin/env python3
"""Copy the playable game into a separate folder for the claude.ai artifact.

Read-only for the project: nothing in the repo is changed. Usage:
  python3 scripts/build_artifact.py <out_dir>

What goes in: index.html, manifest, css/, src/, vendor/, assets/ui, assets/textures,
assets/audio, and every model in MODEL_KEYS as assets/models/<name>.glb.txt (base64):
the artifact host does not serve .glb, and src/assets.js falls back to the .txt copy.
sw.js is left out (service workers are refused inside the claude.ai frame; main.js
already catches that). Prints the file list split into batches of <=250 files / <=60 MB.
"""
import base64
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else sys.exit(__doc__)
if OUT.startswith(ROOT + os.sep) or OUT == ROOT:
    sys.exit('out_dir must be outside the project')
if os.path.exists(OUT):
    shutil.rmtree(OUT)

files = []


def put(rel, data=None):
    dst = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if data is None:
        shutil.copyfile(os.path.join(ROOT, rel), dst)
    else:
        with open(dst, 'w') as f:
            f.write(data)
    files.append(rel)


put('manifest.webmanifest')
# index.html: the repo copy untouched; the artifact copy gets a search description after <title>
html = open(os.path.join(ROOT, 'index.html')).read()
meta = ('<meta name="claude:search" content="The Hellroom: a first-person survival horror game seen through a 1996 handycam. '
        'Sneak through a liminal school, detention block, hospital, mall, pool and museum, find fuses, hide from one resident per chapter '
        'and uncover what happened to class 3-C. Dark VHS look, Indonesian text, keyboard, gamepad and touch controls.">')
if 'claude:search' not in html:
    html = re.sub(r'(</title>)', r'\1\n  ' + meta, html, count=1)
put('index.html', html)
for top in ['css', 'src', 'vendor', 'assets/ui', 'assets/textures', 'assets/audio']:
    for dp, _, fns in os.walk(os.path.join(ROOT, top)):
        for fn in sorted(fns):
            if fn.startswith('.'):
                continue
            put(os.path.relpath(os.path.join(dp, fn), ROOT))

src = open(os.path.join(ROOT, 'src/assets.js')).read()
block = src[src.index('export const MODEL_KEYS = ['):src.index('];', src.index('export const MODEL_KEYS = ['))]
keys = re.findall(r"'([a-z0-9_]+)'", block)
missing = []
for k in keys:
    p = os.path.join(ROOT, 'assets/models', k + '.glb')
    if not os.path.exists(p):
        missing.append(k)
        continue
    put(f'assets/models/{k}.glb.txt', base64.b64encode(open(p, 'rb').read()).decode())

# batches for publish_files: index.html first, then the rest
batches, cur, size = [], [], 0
for rel in files:
    s = os.path.getsize(os.path.join(OUT, rel))
    if cur and (len(cur) >= 250 or size + s > 60 * 1024 * 1024):
        batches.append(cur)
        cur, size = [], 0
    cur.append(rel)
    size += s
if cur:
    batches.append(cur)
json.dump({'out': OUT, 'batches': batches, 'missing_models': missing}, open(os.path.join(OUT, '..', 'artifact_batches.json'), 'w'))
total = sum(os.path.getsize(os.path.join(OUT, r)) for r in files)
print(f'{len(files)} files, {total / 1e6:.1f} MB, {len(batches)} batches, models missing: {missing or "none"}')
