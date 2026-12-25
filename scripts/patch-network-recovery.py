#!/usr/bin/env python3
"""Add bounded connection-stall detection and safe LAN-to-PSN recovery."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(f"{path}: expected one {label} anchor, found {count}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-network-recovery.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    app = root / "src/app.c"

    # A congested LAN can leave the UI in Connecting even when no useful handshake
    # progress is arriving. Give the local route a bounded window, then use the
    # already-paired PSN route once. PSN gets a longer inactivity window.
    replace_once(
        app,
        "#define WAKE_RESEND_MS   1000  /* the one-packet wake-up is resent (chiaki-ng gui/src/qmlbackend.cpp) */\n",
        "#define WAKE_RESEND_MS   1000  /* the one-packet wake-up is resent (chiaki-ng gui/src/qmlbackend.cpp) */\n"
        "#define LAN_CONNECT_STALL_MS 20000u /* switch route if LAN handshake makes no progress */\n"
        "#define PSN_CONNECT_STALL_MS 45000u /* allow slower Internet/UPnP/holepunch stages */\n"
        "#define CONNECT_HARD_TIMEOUT_MS 90000u /* progress cannot keep a dead handshake alive forever */\n",
        "connection watchdog thresholds",
    )
    replace_once(
        app,
        "} g_wake; /* connecting: waking the console first */\n",
        "} g_wake; /* connecting: waking the console first */\n"
        "static Uint32 g_conn_started_at; /* when the current handshake really started (0 = none) */\n"
        "static Uint32 g_conn_progress_at; /* last useful progress event from libchiaki */\n",
        "connection watchdog state",
    )
    replace_once(
        app,
        "static void set_conn(conn_state_t s) {\n"
        "    g_conn = s;\n"
        "    if (s != CONN_CONNECTING) g_wake.on = false;\n",
        "static void conn_attempt_mark(void) {\n"
        "    Uint32 now = SDL_GetTicks();\n"
        "    g_conn_started_at = now ? now : 1;\n"
        "    g_conn_progress_at = g_conn_started_at;\n"
        "}\n"
        "\n"
        "static void set_conn(conn_state_t s) {\n"
        "    g_conn = s;\n"
        "    if (s != CONN_CONNECTING) {\n"
        "        g_wake.on = false;\n"
        "        g_conn_started_at = 0;\n"
        "        g_conn_progress_at = 0;\n"
        "    }\n",
        "connection attempt clock and state cleanup",
    )

    # Restart the inactivity clock when a route is switched. This prevents the
    # time spent on LAN from consuming the PSN handshake's own timeout budget.
    replace_once(
        app,
        "    if (!session_start(&ch, &config_get()->stream)) return false;\n"
        "    g_conn_cfg = ch;\n"
        "    g_conn_fallback = true;\n"
        "    g_progress = 0;\n",
        "    if (!session_start(&ch, &config_get()->stream)) return false;\n"
        "    g_conn_cfg = ch;\n"
        "    g_conn_fallback = true;\n"
        "    conn_attempt_mark();\n"
        "    g_progress = 0;\n",
        "PSN fallback watchdog reset",
    )

    # Mark every successful start, including wake-up and stream-settings restart.
    replace_once(
        app,
        "    set_conn(CONN_CONNECTING);\n"
        "}\n\n/* app_tick while waking:",
        "    conn_attempt_mark();\n"
        "    set_conn(CONN_CONNECTING);\n"
        "}\n\n/* app_tick while waking:",
        "initial connection watchdog start",
    )
    replace_once(
        app,
        "        if (session_start(&g_conn_cfg, &config_get()->stream)) {\n"
        "            notify(APP_CHANGED_PROGRESS); /* waking -> connecting */\n",
        "        if (session_start(&g_conn_cfg, &config_get()->stream)) {\n"
        "            conn_attempt_mark();\n"
        "            notify(APP_CHANGED_PROGRESS); /* waking -> connecting */\n",
        "wake completion watchdog start",
    )
    replace_once(
        app,
        "    if (session_start(&g_conn_cfg, &config_get()->stream)) { /* same console, same route */\n"
        "        g_stream_used = config_get()->stream;\n",
        "    if (session_start(&g_conn_cfg, &config_get()->stream)) { /* same console, same route */\n"
        "        conn_attempt_mark();\n"
        "        g_stream_used = config_get()->stream;\n",
        "stream restart watchdog start",
    )

    # Real progress updates are the only thing that can extend the idle window.
    replace_once(
        app,
        "        case SESSION_EV_PROGRESS:\n"
        "            if (g_conn == CONN_CONNECTING && ev->progress != g_progress) {\n"
        "                g_progress = ev->progress;\n",
        "        case SESSION_EV_PROGRESS:\n"
        "            if (g_conn == CONN_CONNECTING) {\n"
        "                Uint32 now = SDL_GetTicks();\n"
        "                g_conn_progress_at = now ? now : 1;\n"
        "            }\n"
        "            if (g_conn == CONN_CONNECTING && ev->progress != g_progress) {\n"
        "                g_progress = ev->progress;\n",
        "connection progress clock",
    )

    # Bounded recovery: stop a stalled LAN session before starting PSN; never
    # repeatedly alternate routes. If no PSN route exists, leave Connecting and
    # return a useful error instead of spinning forever. A PSN worker is canceled
    # through session_stop() if its own handshake stops reporting progress.
    watchdog = (
        "/* A handshake can otherwise leave the screen on Connecting indefinitely when the\n"
        " * router is congested or a UDP path silently drops traffic. LAN gets one chance and,\n"
        " * when available, one PSN fallback; PSN gets a longer window for its Internet stages. */\n"
        "static void connect_watch_tick(void) {\n"
        "    if (g_conn != CONN_CONNECTING || g_wake.on || g_restart_at || !g_conn_started_at) return;\n"
        "    Uint32 now = SDL_GetTicks();\n"
        "    Uint32 total = now - g_conn_started_at;\n"
        "    Uint32 last = g_conn_progress_at ? g_conn_progress_at : g_conn_started_at;\n"
        "    Uint32 idle = now - last;\n"
        "    Uint32 limit = (g_conn_local && !g_conn_fallback) ? LAN_CONNECT_STALL_MS : PSN_CONNECT_STALL_MS;\n"
        "    if (idle < limit && total < CONNECT_HARD_TIMEOUT_MS) return;\n"
        "\n"
        "    const app_host_t *h = app_host(g_conn_host);\n"
        "    const char *name = h ? h->name : \"the console\";\n"
        "    if (g_conn_local && !g_conn_fallback) {\n"
        "        log_event(LOG_WARN, \"NET\", \"%s: LAN handshake stalled for %u ms; trying the saved PSN route\",\n"
        "                  name, idle);\n"
        "        session_stop();\n"
        "        g_conn_started_at = g_conn_progress_at = 0;\n"
        "        if (fall_back_to_psn(\"local connection timed out\")) return;\n"
        "        conn_fail(\"Could not connect\", \"The local network did not complete Remote Play; check the router and console\");\n"
        "    } else {\n"
        "        log_event(LOG_WARN, \"NET\", \"%s: connection handshake timed out after %u ms; cancel requested\",\n"
        "                  name, total);\n"
        "        session_stop(); /* for PSN this requests cancellation of its detached setup worker */\n"
        "        conn_fail(\"Could not connect\", \"The connection handshake timed out; check the network and try again\");\n"
        "    }\n"
        "    set_conn(CONN_IDLE);\n"
        "    notify(APP_CHANGED_CONN);\n"
        "}\n"
        "\n"
    )
    replace_once(
        app,
        "static void conn_close(void) {\n",
        watchdog + "static void conn_close(void) {\n",
        "connection watchdog function insertion",
    )

    replace_once(
        app,
        "    session_event_t ev;\n"
        "    while (session_poll(&ev)) session_ev(&ev);\n"
        "    session_reg_event_t rev;\n",
        "    session_event_t ev;\n"
        "    while (session_poll(&ev)) session_ev(&ev);\n"
        "    connect_watch_tick();\n"
        "    session_reg_event_t rev;\n",
        "connection watchdog main-loop hook",
    )

    # A local QUIT was previously considered recoverable only for two specific
    # Chiaki enum values. Some PS4 rejection/handshake failures arrive as an
    # unmapped UNKNOWN code, so the app showed "Could not connect / Unknown"
    # and never tried the already-paired PSN route. Preserve the numeric cause
    # in logs and allow exactly one LAN->PSN fallback for any startup QUIT.
    real = root / "src/chiaki/session_real.c"
    replace_once(
        real,
        "            const char *reason =\n"
        "                event->quit.reason_str ? event->quit.reason_str : chiaki_quit_reason_string(event->quit.reason);\n"
        "            /* A refused local session falls in the same reason as a console that never answered: an\n"
        "             * unmapped application reason (0x80108bff is the console saying no) ends up as UNKNOWN,\n"
        "             * like a connect that timed out. Both keep the PSN fallback (a quiet console may be\n"
        "             * elsewhere), and the message names both because the app cannot tell them apart; the\n"
        "             * reason code itself is in libchiaki's own log lines. */\n"
        "            bool local = !g_session.holepunch_session;\n"
        "            if (local && event->quit.reason == CHIAKI_QUIT_REASON_SESSION_REQUEST_UNKNOWN)\n"
        "                reason = \"The console refused or did not answer: if it is on, pair it again with its PIN\";\n"
        "            snprintf(ev.reason, sizeof(ev.reason), \"%s\", reason);\n"
        "            ev.unreachable = local && (event->quit.reason == CHIAKI_QUIT_REASON_SESSION_REQUEST_CONNECTION_REFUSED ||\n"
        "                                       event->quit.reason == CHIAKI_QUIT_REASON_SESSION_REQUEST_UNKNOWN);\n",
        "            const char *reason =\n"
        "                event->quit.reason_str ? event->quit.reason_str : chiaki_quit_reason_string(event->quit.reason);\n"
        "            bool local = !g_session.holepunch_session;\n"
        "            const char *reason_text = reason && reason[0] ? reason : \"Unknown\";\n"
        "            log_msg(\"session: quit route=%s reason=%d (0x%08x): %s\",\n"
        "                    local ? \"LAN\" : \"PSN\", (int)event->quit.reason,\n"
        "                    (unsigned int)event->quit.reason, reason_text);\n"
        "            if (local && event->quit.reason == CHIAKI_QUIT_REASON_SESSION_REQUEST_UNKNOWN)\n"
        "                reason = \"The console refused or did not answer: if it is on, pair it again with its PIN\";\n"
        "            if (!strcmp(reason_text, \"Unknown\") || !strcmp(reason_text, \"unknown\"))\n"
        "                snprintf(ev.reason, sizeof(ev.reason), \"Falha na conexão %s (Chiaki %d / 0x%08X)\",\n"
        "                         local ? \"LAN\" : \"PSN\", (int)event->quit.reason,\n"
        "                         (unsigned int)event->quit.reason);\n"
        "            else\n"
        "                snprintf(ev.reason, sizeof(ev.reason), \"%s\", reason ? reason : \"Unknown\");\n"
        "            /* Any local startup failure may be a packet-loss/handshake failure. app.c\n"
        "             * limits the PSN fallback to one attempt and only while CONNECTING. */\n"
        "            ev.unreachable = local;\n",
        "unmapped local QUIT recovery and raw error telemetry",
    )

    real_source = real.read_text(encoding="utf-8")
    assert "ev.unreachable = local;" in real_source
    assert "session: quit route=%s reason=%d (0x%08x)" in real_source
    assert "Falha na conexão %s (Chiaki %d / 0x%08X)" in real_source

    # The detached PSN handshake worker and the UI/watchdog share these flags.
    # Guard every transition with the same mutex used by psn_cancelled() so a
    # watchdog cancellation cannot race the worker's final handoff to a session.
    replace_once(
        real,
        "    g_psn_cancel = false;\n"
        "    g_psn_connect_active = true;\n"
        "    SDL_Thread *t = SDL_CreateThread(psn_conn_thread, \"psn-connect\", job);\n"
        "    if (!t) {\n"
        "        g_psn_connect_active = false;\n",
        "    if (g_lock) SDL_LockMutex(g_lock);\n"
        "    g_psn_cancel = false;\n"
        "    g_psn_connect_active = true;\n"
        "    if (g_lock) SDL_UnlockMutex(g_lock);\n"
        "    SDL_Thread *t = SDL_CreateThread(psn_conn_thread, \"psn-connect\", job);\n"
        "    if (!t) {\n"
        "        if (g_lock) SDL_LockMutex(g_lock);\n"
        "        g_psn_connect_active = false;\n"
        "        if (g_lock) SDL_UnlockMutex(g_lock);\n",
        "PSN worker state publication",
    )
    replace_once(
        real,
        "    lib_init();\n"
        "    if (g_session_active || g_psn_connect_active || !host || !stream) return false;\n",
        "    lib_init();\n"
        "    bool busy;\n"
        "    if (g_lock) SDL_LockMutex(g_lock);\n"
        "    busy = g_session_active || g_psn_connect_active;\n"
        "    if (g_lock) SDL_UnlockMutex(g_lock);\n"
        "    if (busy || !host || !stream) return false;\n",
        "session start busy-state snapshot",
    )
    replace_once(
        real,
        "void session_stop(void) {\n"
        "    if (g_psn_connect_active) { /* the worker cleans itself up and stops the session if it got one */\n"
        "        g_psn_cancel = true;\n"
        "        return;\n"
        "    }\n"
        "    if (!g_session_active) return;\n",
        "void session_stop(void) {\n"
        "    bool connecting, active;\n"
        "    if (g_lock) SDL_LockMutex(g_lock);\n"
        "    connecting = g_psn_connect_active;\n"
        "    active = g_session_active;\n"
        "    if (connecting) g_psn_cancel = true;\n"
        "    if (g_lock) SDL_UnlockMutex(g_lock);\n"
        "    if (connecting || !active) return;\n",
        "race-free PSN cancellation and session stop",
    )

    updated = app.read_text(encoding="utf-8")
    for expected in [
        "LAN_CONNECT_STALL_MS 20000u",
        "PSN_CONNECT_STALL_MS 45000u",
        "CONNECT_HARD_TIMEOUT_MS 90000u",
        "static void conn_attempt_mark(void)",
        "static void connect_watch_tick(void)",
        "fall_back_to_psn(\"local connection timed out\")",
        "session_stop(); /* for PSN this requests cancellation of its detached setup worker */",
        "connect_watch_tick();",
    ]:
        assert expected in updated, f"Missing connection recovery guard: {expected}"
    assert updated.count("conn_attempt_mark();") >= 4
    real_source = real.read_text(encoding="utf-8")
    assert "busy = g_session_active || g_psn_connect_active;" in real_source
    assert "if (connecting) g_psn_cancel = true;" in real_source
    print("Play network recovery: any unmapped LAN startup failure gets one saved-PSN fallback; raw Chiaki reason is logged; stalled handshakes exit Connecting.")


if __name__ == "__main__":
    main()
