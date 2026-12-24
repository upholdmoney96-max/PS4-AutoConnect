#!/usr/bin/env python3
"""Expose real stream health counters in the in-game Control Center."""
from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: expected exactly one diagnostics anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-stream-diagnostics.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # The UI consumes a compact, real ten-second window from the native session backend.
    replace_once(
        root / "src/chiaki/session.h",
        "typedef struct {\n"
        "    double mbps; /* video payload, Mbit/s */\n"
        "    double fps;  /* frames per second */\n"
        "} session_stats_t;\n",
        "typedef struct {\n"
        "    double mbps; /* video payload, Mbit/s */\n"
        "    double fps;  /* frames per second */\n"
        "    unsigned frames_lost;       /* current diagnostics window */\n"
        "    unsigned frames_recovered;  /* current diagnostics window */\n"
        "    unsigned fec_failures;      /* current diagnostics window */\n"
        "    unsigned video_queue_drops; /* current diagnostics window */\n"
        "    unsigned audio_queue_drops; /* current diagnostics window */\n"
        "    unsigned max_frame_gap_ms;  /* current diagnostics window */\n"
        "    unsigned max_video_push_ms; /* current diagnostics window */\n"
        "    unsigned pace_restarts;     /* total restarts in this session */\n"
        "    int ndl_video_queue_frames;  /* -1 when the NDL version cannot report it */\n"
        "    int ndl_audio_buffered_ms;   /* -1 when the NDL version cannot report it */\n"
        "    long socket_drops;          /* UDP receive drops in the current window; -1 unknown */\n"
        "    int video_feeder_depth;     /* includes the frame being processed; -1 unavailable */\n"
        "    int video_feeder_slots;     /* configured bounded FIFO capacity; -1 unavailable */\n"
        "} session_stats_t;\n",
    )

    real = root / "src/chiaki/session_real.c"
    replace_once(
        real,
        "static bool g_audio_refill = true; /* audio feeder thread: build the queue up before playing */\n",
        "static bool g_audio_refill = true; /* audio feeder thread: build the queue up before playing */\n"
        "#define NDL_QUEUE_SAMPLE_MS 250u\n"
        "static uint32_t g_ndl_queue_sample_ms;\n",
    )
    replace_once(
        real,
        "    int vbuf_max, abuf_max_ms; /* NDL's render queue (frames) and unplayed audio, -1 unknown */\n"
        "    unsigned pace_restarts;    /* smoothing: stalls longer than the delay (pacer_t.restarts) */\n",
        "    int vbuf_max, abuf_max_ms; /* NDL's maximum render queue and unplayed audio in this window */\n"
        "    int ndl_video_queue_frames, ndl_audio_buffered_ms; /* most recent NDL readings, -1 unknown */\n"
        "    unsigned video_queue_drops, audio_queue_drops; /* feeder drops in the last diagnostics window */\n"
        "    long socket_drops_window; /* UDP receive drops in the last diagnostics window, -1 unknown */\n"
        "    unsigned pace_restarts; /* smoothing: stalls longer than the delay (pacer_t.restarts) */\n",
    )
    replace_once(
        real,
        "    int queued = ndl_video_buffered();\n"
        "    if (g_lock) SDL_LockMutex(g_lock);\n"
        "    if (took > g_stats.push_max_ms) g_stats.push_max_ms = took;\n"
        "    if (queued > g_stats.vbuf_max) g_stats.vbuf_max = queued;\n"
        "    g_stats.pace_restarts = g_vpace.restarts;\n"
        "    if (g_lock) SDL_UnlockMutex(g_lock);\n",
        "    uint32_t queue_sample_now = SDL_GetTicks();\n"
        "    bool sample_queue = (uint32_t)(queue_sample_now - g_ndl_queue_sample_ms) >= NDL_QUEUE_SAMPLE_MS;\n"
        "    int queued = -1;\n"
        "    if (sample_queue) {\n"
        "        queued = ndl_video_buffered();\n"
        "        g_ndl_queue_sample_ms = queue_sample_now;\n"
        "    }\n"
        "    if (g_lock) SDL_LockMutex(g_lock);\n"
        "    if (took > g_stats.push_max_ms) g_stats.push_max_ms = took;\n"
        "    if (sample_queue) {\n"
        "        if (queued > g_stats.vbuf_max) g_stats.vbuf_max = queued;\n"
        "        g_stats.ndl_video_queue_frames = queued;\n"
        "    }\n"
        "    g_stats.pace_restarts = g_vpace.restarts;\n"
        "    if (g_lock) SDL_UnlockMutex(g_lock);\n",
    )
    replace_once(
        real,
        "        if (ms > g_stats.abuf_max_ms) g_stats.abuf_max_ms = ms;\n"
        "        if (g_lock) SDL_UnlockMutex(g_lock);\n",
        "        if (ms > g_stats.abuf_max_ms) g_stats.abuf_max_ms = ms;\n"
        "        g_stats.ndl_audio_buffered_ms = ms;\n"
        "        if (g_lock) SDL_UnlockMutex(g_lock);\n",
    )
    replace_once(
        real,
        "    memset(&g_stats, 0, sizeof(g_stats));\n"
        "    g_stats.vbuf_max = g_stats.abuf_max_ms = -1;\n",
        "    memset(&g_stats, 0, sizeof(g_stats));\n"
        "    g_stats.vbuf_max = g_stats.abuf_max_ms = -1;\n"
        "    g_stats.ndl_video_queue_frames = g_stats.ndl_audio_buffered_ms = -1;\n"
        "    g_stats.socket_drops_window = -1;\n",
    )
    replace_once(
        real,
        "    sock_drops_prev = drops;\n"
        "    feeder_stats_t vs, as;\n"
        "    feeder_stats(g_video_feed, &vs, true);\n"
        "    feeder_stats(g_audio_feed, &as, true);\n",
        "    long socket_window = drops >= 0 && sock_drops_prev >= 0 ? drops - sock_drops_prev : -1;\n"
        "    sock_drops_prev = drops;\n"
        "    feeder_stats_t vs, as;\n"
        "    feeder_stats(g_video_feed, &vs, true);\n"
        "    feeder_stats(g_audio_feed, &as, true);\n"
        "    SDL_LockMutex(g_lock);\n"
        "    g_stats.video_queue_drops = vs.dropped;\n"
        "    g_stats.audio_queue_drops = as.dropped;\n"
        "    g_stats.socket_drops_window = socket_window;\n"
        "    SDL_UnlockMutex(g_lock);\n",
    )
    replace_once(
        real,
        "    *out = (session_stats_t){ 0 };\n"
        "    if (!g_session_active || !g_lock) return false;\n"
        "    SDL_LockMutex(g_lock);\n"
        "    bool valid = g_stats.live_valid;\n"
        "    out->mbps = g_stats.live_mbps;\n"
        "    out->fps = g_stats.live_fps;\n"
        "    SDL_UnlockMutex(g_lock);\n",
        "    *out = (session_stats_t){ .ndl_video_queue_frames = -1, .ndl_audio_buffered_ms = -1, .socket_drops = -1 };\n"
        "    if (!g_session_active || !g_lock) return false;\n"
        "    SDL_LockMutex(g_lock);\n"
        "    bool valid = g_stats.live_valid;\n"
        "    out->mbps = g_stats.live_mbps;\n"
        "    out->fps = g_stats.live_fps;\n"
        "    out->frames_lost = g_stats.frames_lost;\n"
        "    out->frames_recovered = g_stats.recovered;\n"
        "    out->fec_failures = g_stats.fec_failures;\n"
        "    out->video_queue_drops = g_stats.video_queue_drops;\n"
        "    out->audio_queue_drops = g_stats.audio_queue_drops;\n"
        "    out->max_frame_gap_ms = g_stats.gap_max_ms;\n"
        "    out->max_video_push_ms = g_stats.push_max_ms;\n"
        "    out->pace_restarts = g_stats.pace_restarts;\n"
        "    out->ndl_video_queue_frames = g_stats.ndl_video_queue_frames;\n"
        "    out->ndl_audio_buffered_ms = g_stats.ndl_audio_buffered_ms;\n"
        "    out->socket_drops = g_stats.socket_drops_window;\n"
        "    SDL_UnlockMutex(g_lock);\n"
        "    /* Query the feeder only after releasing g_lock: feeder workers may update g_stats. */\n"
        "    if (g_video_feed) {\n"
        "        out->video_feeder_depth = (int)feeder_depth(g_video_feed);\n"
        "        out->video_feeder_slots = (int)feeder_slots(g_video_feed);\n"
        "    }\n",
    )

    # The simulator has no NDL or socket telemetry; mark unavailable values explicitly.
    sim = root / "src/chiaki/session.c"
    replace_once(
        sim,
        "    *out = (session_stats_t){ 0 };\n"
        "    if (!g_session.active || !g_session.connected_sent) return false;\n",
        "    *out = (session_stats_t){ .ndl_video_queue_frames = -1, .ndl_audio_buffered_ms = -1, .socket_drops = -1, .video_feeder_depth = -1, .video_feeder_slots = -1 };\n"
        "    if (!g_session.active || !g_session.connected_sent) return false;\n",
    )

    menu = root / "src/ui/stream_menu.c"
    replace_once(
        menu,
        "    lv_obj_t *sheet, *art_box, *name, *time, *chips, *chip[4], *cards[C__N], *vals[C__N], *note, *pad_art;\n",
        "    lv_obj_t *sheet, *art_box, *name, *time, *health, *chips, *chip[4], *cards[C__N], *vals[C__N], *note, *pad_art;\n",
    )
    replace_once(
        menu,
        "static void tick_cb(lv_timer_t *t) {\n"
        "    (void)t;\n"
        "    uint32_t s = lv_tick_elaps(g.started) / 1000;\n"
        "    char rate[64];\n"
        "    session_stats_t st;\n"
        "    if (session_stats(&st)) snprintf(rate, sizeof(rate), BULLET \"%.1f Mbps\" BULLET \"%.0f fps\", st.mbps, st.fps);\n"
        "    else snprintf(rate, sizeof(rate), BULLET \"-- Mbps\" BULLET \"-- fps\");\n"
        "    lv_label_set_text_fmt(g.time, \"Transmitindo\" BULLET \"%02u:%02u:%02u%s\", (unsigned)(s / 3600), (unsigned)(s / 60 % 60),\n"
        "                          (unsigned)(s % 60), rate);\n"
        "}\n",
        "static void tick_cb(lv_timer_t *t) {\n"
        "    (void)t;\n"
        "    uint32_t s = lv_tick_elaps(g.started) / 1000;\n"
        "    char rate[64], video_queue[16], audio_buffer[16], socket_drops[16], feeder_queue[24], health[400];\n"
        "    session_stats_t st;\n"
        "    if (session_stats(&st)) {\n"
        "        snprintf(rate, sizeof(rate), BULLET \"%.1f Mbps\" BULLET \"RX %.0f fps\", st.mbps, st.fps);\n"
        "        if (st.ndl_video_queue_frames >= 0) snprintf(video_queue, sizeof(video_queue), \"%d\", st.ndl_video_queue_frames);\n"
        "        else snprintf(video_queue, sizeof(video_queue), \"n/d\");\n"
        "        if (st.ndl_audio_buffered_ms >= 0) snprintf(audio_buffer, sizeof(audio_buffer), \"%d\", st.ndl_audio_buffered_ms);\n"
        "        else snprintf(audio_buffer, sizeof(audio_buffer), \"n/d\");\n"
        "        if (st.socket_drops >= 0) snprintf(socket_drops, sizeof(socket_drops), \"%ld\", st.socket_drops);\n"
        "        else snprintf(socket_drops, sizeof(socket_drops), \"n/d\");\n"
        "        if (st.video_feeder_depth >= 0 && st.video_feeder_slots > 0)\n"
        "            snprintf(feeder_queue, sizeof(feeder_queue), \"%d/%d\", st.video_feeder_depth, st.video_feeder_slots);\n"
        "        else snprintf(feeder_queue, sizeof(feeder_queue), \"n/d\");\n"
        "        bool feeder_backlog = st.video_feeder_depth >= 0 && st.video_feeder_slots > 0 &&\n"
        "                             st.video_feeder_depth > st.video_feeder_slots / 2;\n"
        "        bool warning = st.frames_lost || st.fec_failures || st.video_queue_drops || st.audio_queue_drops ||\n"
        "                       st.socket_drops > 0 || st.max_frame_gap_ms > 90 || st.max_video_push_ms > 25 ||\n"
        "                       st.ndl_video_queue_frames > 4 || feeder_backlog;\n"
        "        snprintf(health, sizeof(health),\n"
        "                 \"%s\" BULLET \"10 s: perdas %u (rec %u), FEC %u, drops V/A %u/%u, NDL %s fr/%s ms, gap %u ms, push %u ms, UDP %s, fila V %s, pacer %u\",\n"
        "                 warning ? \"ATENÇÃO\" : \"ESTÁVEL\", st.frames_lost, st.frames_recovered, st.fec_failures,\n"
        "                 st.video_queue_drops, st.audio_queue_drops, video_queue, audio_buffer, st.max_frame_gap_ms,\n"
        "                 st.max_video_push_ms, socket_drops, feeder_queue, st.pace_restarts);\n"
        "        lv_obj_set_style_text_color(g.health, C(warning ? COL_WARN : COL_OK), 0);\n"
        "    } else {\n"
        "        snprintf(rate, sizeof(rate), BULLET \"-- Mbps\" BULLET \"-- fps\");\n"
        "        snprintf(health, sizeof(health), \"Diagnóstico: coletando métricas da transmissão...\");\n"
        "        lv_obj_set_style_text_color(g.health, C(COL_MUTED), 0);\n"
        "    }\n"
        "    lv_label_set_text_fmt(g.time, \"Streaming\" BULLET \"%02u:%02u:%02u%s\", (unsigned)(s / 3600), (unsigned)(s / 60 % 60),\n"
        "                          (unsigned)(s % 60), rate);\n"
        "    lv_label_set_text(g.health, health);\n"
        "}\n",
    )
    replace_once(
        menu,
        "    g.time = ctl_label(g.sheet, FONT_CAPTION, COL_MUTED, \"\");\n"
        "    lv_obj_set_pos(g.time, MARGIN_X + 80, 68);\n"
        "    g.chips = ctl_row(g.sheet, SP_M);\n",
        "    g.time = ctl_label(g.sheet, FONT_CAPTION, COL_MUTED, \"\");\n"
        "    lv_obj_set_pos(g.time, MARGIN_X + 80, 68);\n"
        "    g.health = ctl_label(g.sheet, FONT_SMALL, COL_MUTED, \"\");\n"
        "    lv_obj_set_pos(g.health, MARGIN_X, 94);\n"
        "    lv_obj_set_width(g.health, LV_HOR_RES - 2 * MARGIN_X);\n"
        "    g.chips = ctl_row(g.sheet, SP_M);\n",
    )
    replace_once(
        menu,
        "const char *stream_menu_session_text(void) { return g.time ? lv_label_get_text(g.time) : \"\"; }\n",
        "const char *stream_menu_session_text(void) { return g.time ? lv_label_get_text(g.time) : \"\"; }\n"
        "const char *stream_menu_health_text(void) { return g.health ? lv_label_get_text(g.health) : \"\"; }\n",
    )

    menu_h = root / "src/ui/stream_menu.h"
    replace_once(
        menu_h,
        "const char *stream_menu_session_text(void);  /* the session line: clock, live Mbps and fps */\n",
        "const char *stream_menu_session_text(void);  /* the session line: clock, live Mbps and fps */\n"
        "const char *stream_menu_health_text(void);   /* live ten-second diagnostics shown under the header */\n",
    )

    # Keep tests and package builds explicit about the new telemetry surface.
    session_header = (root / "src/chiaki/session.h").read_text(encoding="utf-8")
    real_source = real.read_text(encoding="utf-8")
    menu_source = menu.read_text(encoding="utf-8")
    assert "unsigned frames_lost;" in session_header and "long socket_drops;" in session_header
    assert "out->video_queue_drops = g_stats.video_queue_drops;" in real_source
    assert "out->ndl_video_queue_frames = g_stats.ndl_video_queue_frames;" in real_source
    assert "out->video_feeder_depth = (int)feeder_depth(g_video_feed);" in real_source
    assert "#define NDL_QUEUE_SAMPLE_MS 250u" in real_source
    assert "if (sample_queue)" in real_source
    assert real_source.count("ndl_video_buffered()") == 1
    assert "fila V %s" in menu_source and "RX %.0f fps" in menu_source
    assert "g.health = ctl_label" in menu_source and "stream_menu_health_text" in menu_source
    print("Play live diagnostics: NDL queue sampled at 4 Hz; video push, pacing and network delivery remain unchanged.")


if __name__ == "__main__":
    main()
