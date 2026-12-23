#!/usr/bin/env python3
"""Tighten the native stream queue and align the wired balanced profile."""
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

    # 48 queued frames could retain up to ~800 ms of stale video under decoder pressure.
    # Keep a short bounded queue (~133 ms at 60 fps) so overload is visible quickly rather
    # than turning into growing end-to-end latency. The receive callback remains non-blocking.
    replace_once(root / "src/chiaki/session_real.c",
        "#define VIDEO_SLOTS   48                /* 0.8 s of 60 fps video: the smoothing delay waits here */",
        "#define VIDEO_SLOTS   8                 /* bounded ~133 ms queue at 60 fps; avoids stale-frame buildup */")

    # The Balanced preset must agree with the 20 Mbps wired default, otherwise the panel
    # incorrectly labels a fresh install as Custom and makes the UI confusing.
    replace_once(root / "src/ui/home_settings.c",
        '{ "Balanced", 1920, 1080, 60, 15000 },',
        '{ "Balanced", 1920, 1080, 60, 20000 },')

    print("Play performance patch: short video queue and matching 1080p60/20 Mbps Balanced profile")

if __name__ == "__main__":
    main()
