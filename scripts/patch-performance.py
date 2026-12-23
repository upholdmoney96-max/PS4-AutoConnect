#!/usr/bin/env python3
"""Optimize only the Home panel animation; leave native streaming unchanged."""
from pathlib import Path
import sys

def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: expected exactly one performance patch anchor, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-performance.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # Home tiles used to animate width and height independently. LVGL recalculates
    # layout for both properties on every animation tick, across every tile.
    # Animate one transform property instead: it scales width+height together and
    # does not trigger repeated layout passes. The resting geometry remains TILE_S.
    replace_once(root / "src/ui/home.c",
        "        motion_to(t->tile, MO_W, s, ms, 0, NULL);\n        motion_to(t->tile, MO_H, s, ms, 0, NULL);",
        "        motion_to(t->tile, MO_GROW, s - TILE_S, ms, 0, motion_spring);")

    print("Play panel: tile focus uses one transform animation; video queue, quality profile and decoder are unchanged")

if __name__ == "__main__":
    main()
