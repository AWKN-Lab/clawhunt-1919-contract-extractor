#!/usr/bin/env python3
"""生成 MANIFEST.sha256：仓内全部文件的 SHA256 清单。

不进清单：MANIFEST.sha256 自身、evidence/selftest-setup-sh-20261127.log
（自测输出日志，写入即改变自身哈希，无法列入清单自证）、
.venv、__pycache__、.pytest_cache、.git。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".git"}
SKIP_FILES = {"MANIFEST.sha256", "MANIFEST"}


def main() -> int:
    entries = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if rel.name in SKIP_FILES and rel.parent == Path("."):
            continue
        if rel.as_posix() == "evidence/selftest-setup-sh-20261127.log":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(f"{digest}  {rel.as_posix()}\n")
    manifest = ROOT / "MANIFEST.sha256"
    manifest.write_text("".join(entries), encoding="utf-8")
    print(f"wrote {manifest} ({len(entries)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
