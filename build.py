"""Build dist/<dir>/<name>.crewjam from bots/<name>/{bot.json,rules.md[,crons.json]}.

The remote KiroCrew (0.13.0 source checkout on EC2) imports .crewjam
(manifest crewjam.json, format kirocrew.crewjam) and does not read .kirobot.
To also build .kirobot for a KiroCrew that wants it, add it back to TARGETS.

Run with the KiroCrew backend python, which carries the importer's own checker:
  <KiroCrew.app>/Contents/Resources/backend-dist/kirocrew-backend-arm64/bin/python3 build.py [envs/<env>.json]
Every file is read back through that importer's checks before it is written, so a
format that importer does not accept fails the build.

Without an env file the bundles keep the <placeholder> config values (dist/template/).
With envs/<env>.json, each "- KEY=..." config line whose KEY is in that file gets
the value filled in, and the bundles go to dist/<env>/. The build fails if any
config line is still a <placeholder>, so a filled bundle is ready to use as imported.
"""
import io
import json
import re
import sys
import zipfile
from pathlib import Path

from kiro_crew import crewmate_bundle as reader

ROOT = Path(__file__).parent
ENV_FILE = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ENV = json.loads(ENV_FILE.read_text(encoding="utf-8")) if ENV_FILE else {}
DIST = ROOT / "dist" / (ENV_FILE.stem if ENV_FILE else "template")
DIST.mkdir(parents=True, exist_ok=True)

CONFIG_LINE = re.compile(r"^- ([A-Z_]+)=(.*)$", re.M)


def fill(name: str, rules: str) -> str:
    """Fill config lines from ENV; with an env, refuse leftover placeholders."""
    if not ENV:
        return rules
    filled = CONFIG_LINE.sub(lambda m: f"- {m[1]}={ENV[m[1]]}" if m[1] in ENV else m[0], rules)
    left = [m[1] for m in CONFIG_LINE.finditer(filled) if m[2].startswith("<")]
    if left:
        sys.exit(f"{name}: {ENV_FILE} has no value for {', '.join(left)}")
    return filled

# suffix -> (manifest entry, format id)
TARGETS = {
    ".crewjam": ("crewjam.json", "kirocrew.crewjam"),
}


def bundle(meta: dict, rules: str, manifest_entry: str, fmt: str, crons: list | None = None) -> bytes:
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
    if crons:
        entries["crons.json"] = crons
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
    rules = fill(meta["name"], rules_file.read_text(encoding="utf-8"))
    crons_file = bot_dir / "crons.json"
    crons = json.loads(crons_file.read_text(encoding="utf-8")) if crons_file.is_file() else None
    for suffix, (manifest_entry, fmt) in TARGETS.items():
        data = bundle(meta, rules, manifest_entry, fmt, crons)
        parsed = reader.read_crewmate_file(data)
        reader.crewmate_import_params(parsed.bundle, parsed)  # raises if import would refuse
        out = DIST / f"{meta['name']}{suffix}"
        out.write_bytes(data)
        print("ok", out.name, len(data), "bytes")
