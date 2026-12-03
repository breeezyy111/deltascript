"""Build web/deltascript.html: the template with DeltaScript's Python source embedded.

Run from the repository root:  python web/build.py
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "deltascript"
TEMPLATE = ROOT / "web" / "template.html"
OUTPUT = ROOT / "web" / "deltascript.html"
MARKER = "/*__DELTASCRIPT_FILES__*/{}"


def build():
    files = {p.name: p.read_text(encoding="utf-8") for p in sorted(PACKAGE.glob("*.py"))}
    template = TEMPLATE.read_text(encoding="utf-8")
    if MARKER not in template:
        raise SystemExit(f"marker {MARKER!r} not found in {TEMPLATE}")
    # Escape "</" so embedded source can never close the <script> tag early.
    payload = json.dumps(files, ensure_ascii=False).replace("</", "<\\/")
    OUTPUT.write_text(template.replace(MARKER, payload), encoding="utf-8")
    return OUTPUT, len(files)


if __name__ == "__main__":
    out, count = build()
    print(f"wrote {out.relative_to(ROOT)} ({count} Python files, {out.stat().st_size // 1024} KB)")
