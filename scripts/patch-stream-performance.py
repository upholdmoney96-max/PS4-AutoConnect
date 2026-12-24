#!/usr/bin/env python3
"""Keep the upstream-paced webOS video feeder stable; tune bitrate tiers conservatively."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(f"{path}: expected one tuning anchor, found {count}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-stream-performance.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # Keep the FIFO frame order required by the decoder, but cap its worst-case
    # backlog at 24 frames. The pacer schedules frames; no receive-thread wait is added.
    session = root / "src/chiaki/session_real.c"
    session_source = session.read_text(encoding="utf-8")
    if session_source.count("#define VIDEO_SLOTS   48") != 1:
        raise RuntimeError("session_real.c: expected the upstream 48-slot feeder before tuning")
    session_source = session_source.replace(
        "#define VIDEO_SLOTS   48                /* 0.8 s of 60 fps video: the smoothing delay waits here */",
        "#define VIDEO_SLOTS   24                /* 0.4 s maximum FIFO backlog at 60 fps */",
        1,
    )
    session.write_text(session_source, encoding="utf-8")
    if "queued_before >= 4" in session_source or "queued_before" in session_source:
        raise RuntimeError("session_real.c: unexpected per-frame backpressure wait")
    if "ndl_push_video(data, len, 0);" not in session_source:
        raise RuntimeError("session_real.c: native NDL video feeder anchor missing")

    # Keep the proven stock 1080p60 bitrate at 15 Mbps. Higher tiers remain
    # available, but the top quality tier is not forced above that baseline.
    config = root / "src/config/config.c"
    config_source = config.read_text(encoding="utf-8")
    stock_default = ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false }"
    if config_source.count(stock_default) != 1:
        raise RuntimeError("config.c: expected the stock 1080p60 / 15 Mbps default")

    # Keep the Home panel's High quality preset useful without forcing the
    # 30 Mbps rate from the old preset. Balanced stays at 15 Mbps; High quality
    # becomes 20 Mbps. The custom bitrate control remains available.
    home_settings = root / "src/ui/home_settings.c"
    replace_once(
        home_settings,
        '    { "Alta qualidade", 1920, 1080, 60, 30000 },',
        '    { "Alta qualidade", 1920, 1080, 60, 20000 },',
    )

    menu = root / "src/ui/stream_menu.c"
    replace_once(
        menu,
        "static const int g_smooth_ms[] = { 0, 100, 150, 200 };",
        "static const int g_smooth_ms[] = { 0, 50, 100, 150, 200 };\n"
        "static const int g_quality_bitrate_kbps[] = { 6000, 10000, 15000, 20000 };",
    )
    replace_once(
        menu,
        "static int smooth_index(void) {\n"
        "    int ms = config_get()->stream.smooth_ms, best = 0;\n"
        "    for (int i = 1; i < 4; i++)\n"
        "        if (ms >= g_smooth_ms[i]) best = i;\n"
        "    return best;\n"
        "}",
        "static int smooth_index(void) {\n"
        "    int ms = config_get()->stream.smooth_ms, best = 0;\n"
        "    for (int i = 1; i < 5; i++)\n"
        "        if (ms >= g_smooth_ms[i]) best = i;\n"
        "    return best;\n"
        "}",
    )
    replace_once(menu, "LV_CLAMP(0, cur + dir, 3)", "LV_CLAMP(0, cur + dir, 4)")
    replace_once(
        menu,
        "        s->fps = q % 2 ? 60 : 30;\n"
        "        motion_roll_text(g.note,",
        "        s->fps = q % 2 ? 60 : 30;\n"
        "        if (!s->custom) s->bitrate_kbps = g_quality_bitrate_kbps[q];\n"
        "        motion_roll_text(g.note,",
    )

    feeder = root / "src/media/feeder.c"
    replace_once(
        feeder,
        "struct feeder {\n    SDL_mutex *lock;",
        "struct feeder {\n    bool video_priority;\n    SDL_mutex *lock;",
    )
    replace_once(
        feeder,
        "    feeder_t *f = arg;\n    SDL_LockMutex(f->lock);",
        "    feeder_t *f = arg;\n    if (f->video_priority) SDL_SetThreadPriority(SDL_THREAD_PRIORITY_HIGH);\n    SDL_LockMutex(f->lock);",
    )
    replace_once(
        feeder,
        "    f->n = slots;\n    f->fn = fn;",
        "    f->n = slots;\n    f->fn = fn;\n    f->video_priority = name && !strcmp(name, \"chiaki-video\");",
    )
    final_session = session.read_text(encoding="utf-8")
    if "#define VIDEO_SLOTS   24" not in final_session or "#define VIDEO_SLOTS   48" in final_session:
        raise RuntimeError("session_real.c: bounded 24-slot FIFO was not applied")
    feeder_source = feeder.read_text(encoding="utf-8")
    assert "SDL_SetThreadPriority(SDL_THREAD_PRIORITY_HIGH)" in feeder_source
    assert "video_priority = name && !strcmp(name, \"chiaki-video\")" in feeder_source
    print("Play video tuning: ordered 24-slot FIFO, 50 ms default smoothing and high-priority video feeder; Balanced 15 Mbps / High quality 20 Mbps.")


if __name__ == "__main__":
    main()
