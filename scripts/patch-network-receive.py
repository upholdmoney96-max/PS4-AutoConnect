#!/usr/bin/env python3
"""Reduce contention in the video receive callback and expose the real UDP socket buffer."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(f"{path}: expected one {label} anchor, found {count}: {before[:120]!r}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def patch_function(path: Path, signature: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    start = source.find(signature)
    if start < 0:
        raise RuntimeError(f"{path}: missing {label} function")
    end = source.find("\n}\n", start)
    if end < 0:
        raise RuntimeError(f"{path}: unterminated {label} function")
    end += 3
    block = source[start:end]
    old = block
    block = block.replace("if (g_lock) SDL_LockMutex(g_lock);", "stats_lock();")
    block = block.replace("if (g_lock) SDL_UnlockMutex(g_lock);", "stats_unlock();")
    block = block.replace("SDL_LockMutex(g_lock);", "stats_lock();")
    block = block.replace("SDL_UnlockMutex(g_lock);", "stats_unlock();")
    block = block.replace("if (!g_session_active || !g_lock)", "if (!g_session_active || !stats_mutex())")
    if block == old or "g_stats" not in block:
        raise RuntimeError(f"{path}: {label} did not contain an expected stats lock")
    source = source[:start] + block + source[end:]
    path.write_text(source, encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-network-receive.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    real = root / "src/chiaki/session_real.c"
    header = root / "src/chiaki/session.h"
    sim = root / "src/chiaki/session.c"
    menu = root / "src/ui/stream_menu.c"

    # The packet callback runs on libchiaki's UDP receive thread. Do not make it
    # contend with the app/event mutex used by session_poll(), PSN and UI state.
    replace_once(
        real,
        "static SDL_mutex *g_lock;\n",
        "static SDL_mutex *g_lock;\n"
        "static SDL_mutex *g_stats_lock; /* separate from app/event state: keep receive callbacks short */\n",
        "statistics mutex declaration",
    )
    replace_once(
        real,
        "static void lock_init(void) {\n"
        "    if (!g_lock) g_lock = SDL_CreateMutex();\n"
        "}\n",
        "static void lock_init(void) {\n"
        "    if (!g_lock) g_lock = SDL_CreateMutex();\n"
        "    if (!g_stats_lock) g_stats_lock = SDL_CreateMutex();\n"
        "}\n"
        "\n"
        "/* Fall back to the original mutex only if the small diagnostics mutex cannot be created. */\n"
        "static SDL_mutex *stats_mutex(void) { return g_stats_lock ? g_stats_lock : g_lock; }\n"
        "static void stats_lock(void) {\n"
        "    SDL_mutex *mutex = stats_mutex();\n"
        "    if (mutex) SDL_LockMutex(mutex);\n"
        "}\n"
        "static void stats_unlock(void) {\n"
        "    SDL_mutex *mutex = stats_mutex();\n"
        "    if (mutex) SDL_UnlockMutex(mutex);\n"
        "}\n",
        "separate statistics mutex initialization",
    )

    # Only these functions touch g_stats while holding the app mutex. Move their
    # tiny critical sections to the dedicated mutex; all unrelated g_lock usage
    # (PSN, controller events, discovery and session state) remains unchanged.
    for signature, label in [
        ("static void video_feed_cb(", "video feeder callback"),
        ("static void audio_feed_cb(", "audio feeder callback"),
        ("static void media_begin(", "media initialization"),
        ("static void media_end(", "media shutdown"),
        ("static bool video_sample_cb(", "video receive callback"),
        ("static void session_event_cb(", "session event callback"),
        ("static void stats_tick(", "periodic stream statistics"),
        ("bool session_stats(", "stream statistics snapshot"),
    ]:
        patch_function(real, signature, label)

    # Capture the value actually returned by getsockopt after the OS applies its
    # limits. Linux may report twice the configured SO_RCVBUF value, so the UI
    # deliberately labels it as the kernel-reported value rather than usable bytes.
    replace_once(
        real,
        "    long socket_drops_window; /* UDP receive drops in the last diagnostics window, -1 unknown */\n",
        "    long socket_drops_window; /* UDP receive drops in the last diagnostics window, -1 unknown */\n"
        "    int socket_rcvbuf_bytes; /* exact SO_RCVBUF value reported by getsockopt; -1 unknown */\n",
        "socket buffer telemetry field",
    )
    replace_once(
        real,
        "    g_stats.socket_drops_window = -1;\n",
        "    g_stats.socket_drops_window = -1;\n"
        "    g_stats.socket_rcvbuf_bytes = -1;\n",
        "socket buffer telemetry default",
    )
    replace_once(
        header,
        "    long socket_drops;          /* UDP receive drops in the current window; -1 unknown */\n",
        "    long socket_drops;          /* UDP receive drops in the current window; -1 unknown */\n"
        "    int socket_rcvbuf_bytes;   /* kernel-reported SO_RCVBUF bytes; -1 unknown */\n",
        "public socket buffer telemetry field",
    )

    replace_once(
        real,
        "static void stream_socket_tune(void) {\n"
        "    chiaki_socket_t s = g_session.stream_connection.takion.sock;\n"
        "    int before = 0, after = 0, want = STREAM_RCVBUF;\n"
        "    socklen_t len = sizeof(before);\n"
        "    getsockopt(s, SOL_SOCKET, SO_RCVBUF, &before, &len);\n"
        "    if (setsockopt(s, SOL_SOCKET, SO_RCVBUF, &want, sizeof(want)) != 0) {\n"
        "        log_msg(\"stream: could not enlarge the socket receive buffer (%d bytes)\", before);\n"
        "        return;\n"
        "    }\n"
        "    len = sizeof(after);\n"
        "    getsockopt(s, SOL_SOCKET, SO_RCVBUF, &after, &len);\n"
        "    log_msg(\"stream: socket receive buffer %d -> %d bytes\", before, after);\n"
        "}\n",
        "static void stream_socket_tune(void) {\n"
        "    chiaki_socket_t s = g_session.stream_connection.takion.sock;\n"
        "    int before = -1, after = -1, want = STREAM_RCVBUF;\n"
        "    socklen_t len = sizeof(before);\n"
        "    if (getsockopt(s, SOL_SOCKET, SO_RCVBUF, &before, &len) != 0) before = -1;\n"
        "    if (setsockopt(s, SOL_SOCKET, SO_RCVBUF, &want, sizeof(want)) != 0) {\n"
        "        stats_lock();\n"
        "        g_stats.socket_rcvbuf_bytes = before;\n"
        "        stats_unlock();\n"
        "        log_msg(\"stream: SO_RCVBUF request %d bytes failed; kernel-reported value remains %d bytes\",\n"
        "                want, before);\n"
        "        return;\n"
        "    }\n"
        "    len = sizeof(after);\n"
        "    if (getsockopt(s, SOL_SOCKET, SO_RCVBUF, &after, &len) != 0) after = -1;\n"
        "    stats_lock();\n"
        "    g_stats.socket_rcvbuf_bytes = after;\n"
        "    stats_unlock();\n"
        "    log_msg(\"stream: SO_RCVBUF requested %d bytes; kernel reports %d bytes (previous %d)\",\n"
        "            want, after, before);\n"
        "    if (after > 0 && after < want)\n"
        "        log_msg(\"stream: receive buffer is capped by the TV kernel; app-level settings cannot raise rmem_max\");\n"
        "}\n",
        "checked UDP socket receive buffer tuning",
    )

    # Export the same measurement to the in-game health panel and keep the
    # simulator's unavailable value explicit.
    replace_once(
        real,
        "    *out = (session_stats_t){ .ndl_video_queue_frames = -1, .ndl_audio_buffered_ms = -1, .socket_drops = -1 };\n",
        "    *out = (session_stats_t){ .ndl_video_queue_frames = -1, .ndl_audio_buffered_ms = -1,\n"
        "                               .socket_drops = -1, .socket_rcvbuf_bytes = -1 };\n",
        "socket buffer stats default",
    )
    replace_once(
        real,
        "    out->socket_drops = g_stats.socket_drops_window;\n",
        "    out->socket_drops = g_stats.socket_drops_window;\n"
        "    out->socket_rcvbuf_bytes = g_stats.socket_rcvbuf_bytes;\n",
        "socket buffer stats export",
    )
    replace_once(
        sim,
        ".socket_drops = -1, .video_feeder_depth = -1",
        ".socket_drops = -1, .socket_rcvbuf_bytes = -1, .video_feeder_depth = -1",
        "simulator socket buffer stats",
    )

    replace_once(
        menu,
        "    char rate[64], video_queue[16], audio_buffer[16], socket_drops[16], feeder_queue[24], health[400];\n",
        "    char rate[64], video_queue[16], audio_buffer[16], socket_drops[16], socket_buffer[16], feeder_queue[24], health[400];\n",
        "socket buffer UI variable",
    )
    replace_once(
        menu,
        "        if (st.socket_drops >= 0) snprintf(socket_drops, sizeof(socket_drops), \"%ld\", st.socket_drops);\n"
        "        else snprintf(socket_drops, sizeof(socket_drops), \"n/d\");\n",
        "        if (st.socket_drops >= 0) snprintf(socket_drops, sizeof(socket_drops), \"%ld\", st.socket_drops);\n"
        "        else snprintf(socket_drops, sizeof(socket_drops), \"n/d\");\n"
        "        if (st.socket_rcvbuf_bytes >= 0)\n"
        "            snprintf(socket_buffer, sizeof(socket_buffer), \"%d\", (st.socket_rcvbuf_bytes + 1023) / 1024);\n"
        "        else snprintf(socket_buffer, sizeof(socket_buffer), \"n/d\");\n",
        "socket buffer UI value",
    )
    replace_once(
        menu,
        "\"%s\" BULLET \"10 s: perdas %u (rec %u), FEC %u, drops V/A %u/%u, NDL %s fr/%s ms, gap %u ms, push %u ms, UDP %s, fila V %s, pacer %u\",\n",
        "\"%s\" BULLET \"10 s: perdas %u (rec %u), FEC %u, drops V/A %u/%u, NDL %s fr/%s ms, gap %u ms, push %u ms, UDP %s / SO_RCVBUF %s KB, fila V %s, pacer %u\",\n",
        "socket buffer UI label",
    )
    replace_once(
        menu,
        "                 st.max_video_push_ms, socket_drops, feeder_queue, st.pace_restarts);\n",
        "                 st.max_video_push_ms, socket_drops, socket_buffer, feeder_queue, st.pace_restarts);\n",
        "socket buffer UI argument",
    )

    # Regression guards: the receive callback and its media peers must no longer
    # acquire the app/event mutex for telemetry; LAN/PSN code remains untouched.
    source = real.read_text(encoding="utf-8")
    for signature in [
        "static bool video_sample_cb(",
        "static void video_feed_cb(",
        "static void audio_feed_cb(",
        "static void session_event_cb(",
    ]:
        start = source.index(signature)
        end = source.index("\n}\n", start) + 3
        block = source[start:end]
        assert "SDL_LockMutex(g_lock)" not in block, f"hot path still uses app mutex: {signature}"
        assert "stats_lock();" in block, f"dedicated stats lock missing: {signature}"

    assert "static SDL_mutex *g_stats_lock;" in source
    assert "stats_mutex(void)" in source
    assert "g_stats.socket_rcvbuf_bytes = after;" in source
    assert "SO_RCVBUF requested %d bytes; kernel reports %d bytes" in source
    assert "out->socket_rcvbuf_bytes = g_stats.socket_rcvbuf_bytes;" in source
    assert "SO_RCVBUF %s KB" in menu.read_text(encoding="utf-8")
    assert "#define STREAM_RCVBUF (4 * 1024 * 1024)" in source
    assert source.count("info.packet_loss_max = 0.05;") == 2
    assert source.count("info.video_profile_auto_downgrade = true;") == 2
    assert source.count("info.enable_idr_on_fec_failure = true;") == 2
    assert "stream_socket_drops" in source
    print("Play network receive: hot-path telemetry isolated from app mutex; UDP buffer request/result measured and surfaced; FEC/IDR and PSN/LAN paths preserved.")


if __name__ == "__main__":
    main()
