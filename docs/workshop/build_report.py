"""Inline docs/workshop/img/*.jpg into template.html -> kirocrew-bots-workshop.html (one self-contained file)."""
import base64
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
template = (HERE / "template.html").read_text(encoding="utf-8")


def inline(match: re.Match) -> str:
    path = HERE / "img" / match[1]
    if not path.is_file():
        sys.exit(f"missing image: {path}")
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()


html = re.sub(r"\{\{([\w.-]+\.jpg)\}\}", inline, template)
out = HERE / "kirocrew-bots-workshop.html"
out.write_text(html, encoding="utf-8")
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
