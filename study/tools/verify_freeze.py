"""Verify the published source and data commitments without running the package."""
from pathlib import Path
import hashlib
import json

root=Path(__file__).resolve().parents[1]
src=root/'src'/'better_garch'
lock=src/'data'/'prospective_lock.json'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
meta=json.loads(lock.read_bytes())
for base,scope in [(src,'package'),(root,'sources')]:
    for name,h in meta[scope].items():
        path=(root/'docs'/'pyproject_v5.toml') if name=='pyproject.toml' else base/name
        if sha(path)!=h:raise SystemExit('Changed v0.5 input: '+name)
manifest=root/'SHA256SUMS.json'
if not manifest.exists():raise SystemExit('Missing SHA256SUMS.json')
if manifest.exists():
    for name,h in json.loads(manifest.read_bytes()).items():
        if sha(root/name)!=h:raise SystemExit('Changed: '+name)
print('Verified | SHA256 prospective_lock.json |',sha(lock))

print('Verified | full v0.7 source inventory |',sha(manifest))
for filename in ("smile_lock6.json", "sobol7.json"):
    meta=json.loads((src/"data"/filename).read_bytes())
    for name,h in meta["files"].items():
        if sha(src/name)!=h:raise SystemExit(f"Changed input in {filename}: {name}")
    print("Verified |",filename,sha(src/"data"/filename))
