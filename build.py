"""Build dist/<name>.kirobot from bots/<name>/{bot.json,rules.md}.

Run with the KiroCrew backend python, which carries the importer's own checker:
  <KiroCrew.app>/Contents/Resources/backend-dist/kirocrew-backend-arm64/bin/python3 build.py
Every file is read back through the importer's checks before it is written.
"""
import io
import json
import zipfile
from pathlib import Path

from kiro_crew import crewmate_bundle as reader

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
DIST.mkdir(exist_ok=True)

for bot_dir in sorted((ROOT / "bots").iterdir()):
    meta_file, rules_file = bot_dir / "bot.json", bot_dir / "rules.md"
    if not (meta_file.is_file() and rules_file.is_file()):
        continue
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    manifest = {
        "format": reader.CREWMATE_FORMAT,
        "formatVersion": 1,
        "name": meta["name"],
        "description": meta["description"],
        "skills": [],
    }
    entries = {
        reader.MANIFEST_ENTRY: manifest,
        "agent.json": {"mcpServers": {}, "skills": []},
        "rules.json": {"rules": rules_file.read_text(encoding="utf-8")},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, obj in entries.items():
            zf.writestr(name, json.dumps(obj, ensure_ascii=False, indent=2))
    data = buf.getvalue()
    parsed = reader.read_crewmate_file(data)
    reader.crewmate_import_params(parsed.bundle, parsed)  # raises if import would refuse
    out = DIST / f"{meta['name']}.kirobot"
    out.write_bytes(data)
    print("ok", out.name, len(data), "bytes")
