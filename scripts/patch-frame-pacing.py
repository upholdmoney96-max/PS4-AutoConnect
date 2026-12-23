#!/usr/bin/env python3
"""Improve frame pacing precision and migrate the default to gentle smoothing."""
from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: expected exactly one frame-pacing anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-frame-pacing.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # Version 2 migrates the old default (smoothing off) to a modest 100 ms
    # jitter cushion once. A user who chooses Off after upgrading keeps that
    # choice because subsequent saves write version 2.
    config = root / "src/config/config.c"
    replace_once(config, "#define FILE_VERSION 1", "#define FILE_VERSION 3")
    replace_once(
        config,
        ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false },",
        ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false, .smooth_ms = 75 },",
    )
    replace_once(
        config,
        "static config_t g_config = { DEFAULT_CONFIG };\n",
        "static config_t g_config = { DEFAULT_CONFIG };\nstatic int g_config_file_version = 1;\n",
    )
    replace_once(
        config,
        '    else if (!strcmp(k, "version")) {\n'
        '        if (get_int(v, 0, 1000, &n) && n != FILE_VERSION) log_msg("config: file version %d, reading what we know", n);\n'
        "    } else if (!strcmp(k, \"device_uid\")) {\n",
        '    else if (!strcmp(k, "version")) {\n'
        "        if (get_int(v, 0, 1000, &n)) {\n"
        "            g_config_file_version = n;\n"
        '            if (n != FILE_VERSION) log_msg("config: file version %d, reading what we know", n);\n'
        "        }\n"
        "    } else if (!strcmp(k, \"device_uid\")) {\n",
    )
    replace_once(
        config,
        "static void reset(void) {\n"
        "    g_config = g_defaults;\n",
        "static void reset(void) {\n"
        "    g_config = g_defaults;\n"
        "    g_config_file_version = 1;\n",
    )
    replace_once(
        config,
        "    fclose(f);\n"
        "    validate();\n",
        "    fclose(f);\n"
        "    if ((g_config_file_version < 2 && g_config.stream.smooth_ms == 0) ||\n"
        "        (g_config_file_version < 3 && g_config.stream.smooth_ms == 100)) {\n"
        "        g_config.stream.smooth_ms = 75;\n"
        '        log_msg("config: enabled 75 ms smoothing for lower-latency frame pacing");\n'
        "    }\n"
        "    validate();\n",
    )

    # Keep a small jitter reserve rather than adapting all the way down to 15 ms.
    pacer_h = root / "src/media/pacer.h"
    replace_once(pacer_h, "#define PACER_MARGIN_MS 15.0", "#define PACER_MARGIN_MS 25.0")

    # SDL_Delay has millisecond granularity. Sleep coarsely, then use SDL's
    # high-resolution monotonic counter for the final part of each 60 Hz slot.
    # This does not block libchiaki's UDP receive thread: it runs on the feeder.
    session = root / "src/chiaki/session_real.c"
    replace_once(
        session,
        "/* video feeder thread: the still-encoded NAL units go to the TV's hardware decoder */\n"
        "static void video_feed_cb",
        "/* video feeder thread: the still-encoded NAL units go to the TV's hardware decoder */\n"
        "static Uint64 g_video_perf_base, g_video_perf_freq;\n"
        "static uint32_t g_video_ticks_base;\n"
        "\n"
        "static double video_clock_ms(void) {\n"
        "    if (!g_video_perf_freq) return (double)SDL_GetTicks();\n"
        "    Uint64 now = SDL_GetPerformanceCounter();\n"
        "    return (double)g_video_ticks_base +\n"
        "           (double)(now - g_video_perf_base) * 1000.0 / (double)g_video_perf_freq;\n"
        "}\n"
        "\n"
        "static void video_wait_until(double due_ms) {\n"
        "    for (;;) {\n"
        "        double remaining = due_ms - video_clock_ms();\n"
        "        if (remaining <= 0.0) break;\n"
        "        if (remaining > 2.0) {\n"
        "            Uint32 coarse_ms = (Uint32)(remaining - 1.0);\n"
        "            if (coarse_ms) SDL_Delay(coarse_ms);\n"
        "        }\n"
        "    }\n"
        "}\n"
        "\n"
        "static void video_feed_cb",
    )
    replace_once(
        session,
        "    ndl_open(stream); /* best effort: real on the TV, a stub otherwise */\n"
        "    chiaki_opus_decoder_init(&g_opus, &g_log);\n",
        "    ndl_open(stream); /* best effort: real on the TV, a stub otherwise */\n"
        "    g_video_perf_base = SDL_GetPerformanceCounter();\n"
        "    g_video_perf_freq = SDL_GetPerformanceFrequency();\n"
        "    g_video_ticks_base = SDL_GetTicks();\n"
        "    chiaki_opus_decoder_init(&g_opus, &g_log);\n",
    )
    replace_once(
        session,
        "        int32_t wait = (int32_t)(due - (double)SDL_GetTicks());\n"
        "        if (wait > 0) SDL_Delay((Uint32)wait);\n",
        "        video_wait_until(due);\n",
    )

    # Confirm the intended build-time invariants before returning to CI.
    cfg = config.read_text(encoding="utf-8")
    real = session.read_text(encoding="utf-8")
    pacer = pacer_h.read_text(encoding="utf-8")
    assert "FILE_VERSION 3" in cfg and ".smooth_ms = 75" in cfg
    assert "g_config_file_version < 2" in cfg and "g_config_file_version < 3" in cfg and "g_config.stream.smooth_ms = 75" in cfg
    assert "video_wait_until(due);" in real and "SDL_GetPerformanceCounter()" in real
    assert "PACER_MARGIN_MS 25.0" in pacer
    print("Play frame pacing: 75 ms default/migration, 25 ms jitter reserve, high-resolution frame-slot waits.")


if __name__ == "__main__":
    main()
