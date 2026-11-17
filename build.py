"""Build dist/<name>.kirobot and dist/<name>.crewjam from bots/<name>/{bot.json,rules.md}.

KiroCrew builds disagree on the bundle format:
  .kirobot  (manifest kirobot.json, format kirocrew.kirobot)  -- e.g. desktop 0.12.x
  .crewjam  (manifest crewjam.json, format kirocrew.crewjam)  -- e.g. the 0.13.0 source checkout on EC2
Import whichever one your KiroCrew's import page asks for.

Run with the KiroCrew backend python, which carries the importer's own checker:
  <KiroCrew.app>/Contents/Resources/backend-dist/kirocrew-backend-arm64/bin/python3 build.py
Every file is read back through that importer's checks before it is written, so a
format that importer does not accept fails the build.
"""
import io
import json
import zipfile
from pathlib import Path

from kiro_crew import crewmate_bundle as reader

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
DIST.mkdir(exist_ok=True)

# suffix -> (manifest entry, format id)
TARGETS = {
    ".kirobot": ("kirobot.json", "kirocrew.kirobot"),
    ".crewjam": ("crewjam.json", "kirocrew.crewjam"),
}


def bundle(meta: dict, rules: str, manifest_entry: str, fmt: str) -> bytes:
    manifest = {
        "format": fmt,
        "formatVersion": 1,
        "name": meta["name"],
        "description": meta["description"],
        "skills": [],
    }
    entries = {
        manifest_entry: manifest,
        "agent.json": {"mcpServers": {}, "skills": []},
        "rules.json": {"rules": rules},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, obj in entries.items():
            zf.writestr(name, json.dumps(obj, ensure_ascii=False, indent=2))
    return buf.getvalue()


for bot_dir in sorted((ROOT / "bots").iterdir()):
    meta_file, rules_file = bot_dir / "bot.json", bot_dir / "rules.md"
    if not (meta_file.is_file() and rules_file.is_file()):
        continue
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    rules = rules_file.read_text(encoding="utf-8")
    for suffix, (manifest_entry, fmt) in TARGETS.items():
        data = bundle(meta, rules, manifest_entry, fmt)
        parsed = reader.read_crewmate_file(data)
        reader.crewmate_import_params(parsed.bundle, parsed)  # raises if import would refuse
        out = DIST / f"{meta['name']}{suffix}"
        out.write_bytes(data)
        print("ok", out.name, len(data), "bytes")
