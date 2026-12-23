#!/usr/bin/env python3
"""Tune the native webOS video path without touching PSN/LAN discovery or audio."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(f"{path}: expected one video tuning anchor, found {count}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-stream-performance.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    session = root / "src/chiaki/session_real.c"
    replace_once(
        session,
        "#define VIDEO_SLOTS   48                /* 0.8 s of 60 fps video: the smoothing delay waits here */",
        "#define VIDEO_SLOTS   24                /* 0.4 s maximum backlog; enough for the 200 ms smoother */",
    )

    # NDL_DirectVideoPlay is the hardware-decoder input. Its render queue holds at most
    # five frames on the observed webOS implementation. Keep one slot of headroom:
    # pause only this feeder thread briefly, never libchiaki's network receive thread.
    replace_once(
        session,
        "    uint32_t t0 = SDL_GetTicks();\n"
        "    ndl_push_video(data, len, 0);",
        "    int queued_before = ndl_video_buffered();\n"
        "    for (unsigned waited = 0; queued_before >= 4 && waited < 12; waited++) {\n"
        "        SDL_Delay(1);\n"
        "        queued_before = ndl_video_buffered();\n"
        "    }\n"
        "    uint32_t t0 = SDL_GetTicks();\n"
        "    ndl_push_video(data, len, 0);",
    )

    # A higher 1080p60 target improves compression detail on wired LAN. Keep custom
    # imported profiles untouched; migrate only the old stock 15 Mbps preset.
    config = root / "src/config/config.c"
    source = config.read_text(encoding="utf-8")
    old_default = ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false }"
    new_default = ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 20000, .hdr = false }"
    # patch-audio-controls.py already promotes the stock preset to 20 Mbps.
    # Accept that value as well as the pristine 15 Mbps base so the two patches compose.
    old_count = source.count(old_default)
    new_count = source.count(new_default)
    if old_count == 1 and new_count == 0:
        source = source.replace(old_default, new_default, 1)
    elif old_count == 0 and new_count == 1:
        pass
    else:
        raise RuntimeError(
            f"config.c: expected exactly one stock 1080p60 preset at 15 or 20 Mbps; "
            f"found 15 Mbps={old_count}, 20 Mbps={new_count}"
        )

    old_validate = "    if (s->fps != 30 && s->fps != 60) s->fps = g_defaults.stream.fps;\n"
    new_validate = (
        old_validate
        + "    if (!s->custom && s->width == 1920 && s->height == 1080 && s->fps == 60 &&\n"
        + "        s->bitrate_kbps == 15000) s->bitrate_kbps = 20000; /* migrate the old stock preset only */\n"
    )
    if source.count(old_validate) != 1:
        raise RuntimeError("config.c: stream validation anchor changed")
    config.write_text(source.replace(old_validate, new_validate, 1), encoding="utf-8")

    # When the user selects a quality tier, scale bitrate with resolution and frame
    # rate. Custom/imported profiles are never overwritten.
    menu = root / "src/ui/stream_menu.c"
    replace_once(
        menu,
        "static const int g_smooth_ms[] = { 0, 100, 150, 200 };",
        "static const int g_smooth_ms[] = { 0, 100, 150, 200 };\n"
        "static const int g_quality_bitrate_kbps[] = { 6000, 10000, 12000, 20000 };",
    )
    replace_once(
        menu,
        "        s->fps = q % 2 ? 60 : 30;\n"
        "        motion_roll_text(g.note,",
        "        s->fps = q % 2 ? 60 : 30;\n"
        "        if (!s->custom) s->bitrate_kbps = g_quality_bitrate_kbps[q];\n"
        "        motion_roll_text(g.note,",
    )

    print("Play video tuning: NDL hardware-queue backpressure, bounded 24-slot feeder, and resolution/FPS-aware bitrate presets.")


if __name__ == "__main__":
    main()
