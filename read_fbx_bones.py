"""
Quick FBX bone-name extractor.
Works on ASCII or binary FBX.  Looks for lines like:
    Model: 12345, "Model::Hips", "LimbNode"
and prints the bone names found.
"""
import re
import sys

fbx_path = r"c:\Users\Krish\Desktop\projects\Blender-MoCap\X Bot.fbx"

try:
    with open(fbx_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
except Exception as e:
    print("Could not read file:", e)
    sys.exit(1)

# Pattern: Model: <id>, "Model::<BoneName>", "LimbNode"
pattern = re.compile(r'Model:\s*\d+,\s*"Model::([^"]+)",\s*"(LimbNode|Root)"')
bones = []
for m in pattern.finditer(content):
    bones.append((m.group(1), m.group(2)))

if not bones:
    pattern3 = re.compile(r'"([A-Za-z][A-Za-z0-9_: ]*)",\s*"LimbNode"')
    for m in pattern3.finditer(content):
        bones.append((m.group(1), "LimbNode"))

if not bones:
    print("No bones found via text parsing. Trying binary scan...")
    with open(fbx_path, "rb") as f:
        raw = f.read()
    idx = 0
    while True:
        pos = raw.find(b"LimbNode", idx)
        if pos == -1:
            break
        chunk = raw[max(0, pos-128):pos]
        parts = chunk.split(b"\x00")
        for part in reversed(parts):
            decoded = part.decode("ascii", errors="ignore").strip()
            if len(decoded) > 2 and all(c.isprintable() for c in decoded):
                bones.append((decoded, "LimbNode"))
                break
        idx = pos + 1

unique_bones = []
seen = set()
for name, typ in bones:
    if name not in seen:
        seen.add(name)
        unique_bones.append((name, typ))

print(f"\nFound {len(unique_bones)} bones:\n")
for name, typ in unique_bones:
    print(f"  {name}  [{typ}]")
