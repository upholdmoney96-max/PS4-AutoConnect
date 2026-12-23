#!/usr/bin/env python3
"""Match the video pacer to the actual incoming frame cadence and reduce CPU spin."""
from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: expected exactly one adaptive-cadence anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-adaptive-cadence.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    session = root / "src/chiaki/session_real.c"

    # pushed_ms is captured when each encoded frame enters the video feeder.
    # Ignore sub-frame bursts and long stalls; estimate the real stream cadence
    # from plausible 30/60 fps intervals instead of assuming the requested FPS
    # is always the cadence actually delivered by the PS4.
    replace_once(
        session,
        "static double g_frame_ms = 1000.0 / 60;\n"
        "static SDL_atomic_t g_av_delay_ms;",
        "static double g_frame_ms = 1000.0 / 60;\n"
        "static double g_frame_interval_ema_ms;\n"
        "static uint32_t g_last_video_push_ms;\n"
        "static bool g_have_video_push_time;\n"
        "static SDL_atomic_t g_av_delay_ms;",
    )
    replace_once(
        session,
        "/* video feeder thread: the still-encoded NAL units go to the TV's hardware decoder */\n"
        "static Uint64 g_video_perf_base, g_video_perf_freq;",
        "/* Estimate delivered cadence: the console may deliver 30 fps even when the request is 60. */\n"
        "static void video_update_cadence(uint32_t pushed_ms) {\n"
        "    if (g_have_video_push_time) {\n"
        "        uint32_t delta = pushed_ms - g_last_video_push_ms;\n"
        "        if (delta >= 10 && delta <= 45) {\n"
        "            if (g_frame_interval_ema_ms <= 0.0) g_frame_interval_ema_ms = (double)delta;\n"
        "            else g_frame_interval_ema_ms = g_frame_interval_ema_ms * 0.80 + (double)delta * 0.20;\n"
        "            if (g_frame_interval_ema_ms < 12.0) g_frame_interval_ema_ms = 12.0;\n"
        "            if (g_frame_interval_ema_ms > 40.0) g_frame_interval_ema_ms = 40.0;\n"
        "            g_frame_ms = g_frame_interval_ema_ms;\n"
        "        }\n"
        "    }\n"
        "    g_last_video_push_ms = pushed_ms;\n"
        "    g_have_video_push_time = true;\n"
        "}\n"
        "\n"
        "/* video feeder thread: the still-encoded NAL units go to the TV's hardware decoder */\n"
        "static Uint64 g_video_perf_base, g_video_perf_freq;",
    )
    replace_once(
        session,
        "    int smooth = config_get()->stream.smooth_ms;\n"
        "    if (smooth > 0) {",
        "    video_update_cadence(pushed_ms);\n"
        "    int smooth = config_get()->stream.smooth_ms;\n"
        "    if (smooth > 0) {",
    )
    replace_once(
        session,
        "    g_frame_ms = 1000.0 / (stream->fps > 0 ? stream->fps : 60);\n"
        "    SDL_AtomicSet(&g_av_delay_ms, 0);",
        "    g_frame_ms = 1000.0 / (stream->fps > 0 ? stream->fps : 60);\n"
        "    g_frame_interval_ema_ms = 0.0;\n"
        "    g_last_video_push_ms = 0;\n"
        "    g_have_video_push_time = false;\n"
        "    SDL_AtomicSet(&g_av_delay_ms, 0);",
    )

    # Keep the final high-resolution spin under 0.5 ms instead of 2 ms per frame.
    replace_once(
        session,
        "        if (remaining > 2.0) {\n"
        "            Uint32 coarse_ms = (Uint32)(remaining - 1.0);",
        "        if (remaining > 1.5) {\n"
        "            Uint32 coarse_ms = (Uint32)(remaining - 0.5);",
    )

    # Offer lower-latency smoothing choices, keeping Off available for A/B tests.
    menu = root / "src/ui/stream_menu.c"
    replace_once(
        menu,
        "static const int g_smooth_ms[] = { 0, 100, 150, 200 };",
        "static const int g_smooth_ms[] = { 0, 50, 75, 100, 150, 200 };",
    )

    source = session.read_text(encoding="utf-8")
    assert "video_update_cadence(pushed_ms);" in source
    assert "g_frame_interval_ema_ms * 0.80" in source
    assert "g_have_video_push_time = false;" in source
    assert "remaining > 1.5" in source
    assert "static const int g_smooth_ms[] = { 0, 50, 75, 100, 150, 200 };" in menu.read_text(encoding="utf-8")
    print("Play adaptive cadence: measures delivered 30/60 fps cadence, ignores burst/stall outliers, reduces feeder spin and offers 50/75 ms smoothing.")
    

if __name__ == "__main__":
    main()
