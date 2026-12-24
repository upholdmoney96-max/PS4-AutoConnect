#!/usr/bin/env python3
"""Reduce per-frame CPU spinning without changing the video cadence or decoder path."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(
            f"{path}: expected one high-resolution wait anchor, found {count}: {before[:120]!r}"
        )
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-pacer-cpu.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    session = root / "src/chiaki/session_real.c"

    # SDL_Delay has millisecond granularity. Sleep closer to the deadline and
    # leave a shorter final interval to the monotonic high-resolution counter.
    # The pacer cadence, 48-slot feeder, NDL decoder and network thread are unchanged.
    replace_once(
        session,
        "        if (remaining > 2.0) {\n"
        "            Uint32 coarse_ms = (Uint32)(remaining - 1.0);\n"
        "            if (coarse_ms) SDL_Delay(coarse_ms);\n",
        "        /* Reduce the tight-spin window from ~2 ms to at most ~1.5 ms. */\n"
        "        if (remaining > 1.5) {\n"
        "            Uint32 coarse_ms = (Uint32)(remaining - 0.5);\n"
        "            if (coarse_ms) SDL_Delay(coarse_ms);\n",
    )

    updated = session.read_text(encoding="utf-8")
    assert "remaining > 1.5" in updated
    assert "(Uint32)(remaining - 0.5)" in updated
    assert "video_wait_until(due);" in updated
    assert "#define VIDEO_SLOTS   24" in updated
    assert "queued_before" not in updated
    print("Play frame wait: smaller high-resolution busy-spin window; cadence and 24-slot FIFO preserved.")


if __name__ == "__main__":
    main()
