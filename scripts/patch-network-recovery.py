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
        "#define PSN_CONNECT_STALL_MS 75000u /* allow slower Internet/UPnP/holepunch stages */\n"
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

    # Chiaki's PSN RUDP INIT/COOKIE errors returned before assigning quit_reason.
    # The event therefore arrived as NONE (0), hiding the real network failure.
    chiaki_session = root / "chiaki-ng/lib/src/session.c"
    replace_once(
        chiaki_session,
        "\t\t\tCHIAKI_LOGE(session->log, \"SESSION START THREAD - Failed to init rudp\");\n"
        "\t\t\treturn err;\n"
        "\t\t}\n",
        "\t\t\tCHIAKI_LOGE(session->log, \"SESSION START THREAD - Failed to init rudp\");\n"
        "\t\t\tsession->quit_reason = err == CHIAKI_ERR_CANCELED ? CHIAKI_QUIT_REASON_STOPPED : CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED;\n"
        "\t\t\tif (err != CHIAKI_ERR_CANCELED && !session->quit_reason_str) {\n"
        "\t\t\t\tchar reason[160];\n"
        "\t\t\t\tsnprintf(reason, sizeof(reason), \"PSN RUDP INIT failed: %s\", chiaki_error_string(err));\n"
        "\t\t\t\tsession->quit_reason_str = strdup(reason);\n"
        "\t\t\t}\n"
        "\t\t\treturn err;\n"
        "\t\t}\n",
        "PSN RUDP INIT quit reason",
    )
    replace_once(
        chiaki_session,
        "\t\t\tCHIAKI_LOGE(session->log, \"SESSION START THREAD - Failed to pass rudp cookie\");\n"
        "\t\t\treturn err;\n"
        "\t\t}\n",
        "\t\t\tCHIAKI_LOGE(session->log, \"SESSION START THREAD - Failed to pass rudp cookie\");\n"
        "\t\t\tsession->quit_reason = err == CHIAKI_ERR_CANCELED ? CHIAKI_QUIT_REASON_STOPPED : CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED;\n"
        "\t\t\tif (err != CHIAKI_ERR_CANCELED && !session->quit_reason_str) {\n"
        "\t\t\t\tchar reason[160];\n"
        "\t\t\t\tsnprintf(reason, sizeof(reason), \"PSN RUDP COOKIE failed: %s\", chiaki_error_string(err));\n"
        "\t\t\t\tsession->quit_reason_str = strdup(reason);\n"
        "\t\t\t}\n"
        "\t\t\treturn err;\n"
        "\t\t}\n",
        "PSN RUDP COOKIE quit reason",
    )

    # PSN registration is part of the connection handshake. The old 10-second
    # wait canceled slower but valid RUDP registration attempts. Worse, the
    # session mutex stayed locked while regist_fini() joined a callback that
    # itself needs that mutex. Extend the bounded wait and release the mutex
    # before stopping/joining the registration worker.
    regist_timeout = (
        "#define SESSION_EXPECT_CTRL_START_MS    10000\n"
    )
    replace_once(
        chiaki_session,
        regist_timeout,
        regist_timeout + "#define SESSION_EXPECT_PSN_REGIST_MS    60000 /* PSN holepunch + RUDP registration can be slower */\n",
        "PSN registration timeout constant",
    )

    # Preserve the original error: CHECK_STOP used to overwrite PSN_REGIST_FAILED
    # with STOPPED whenever the registration callback requested session shutdown.
    slash = chr(92)
    nl = "\n"
    check_before = (
        "#define CHECK_STOP(quit_label) do { " + slash + nl
        + "\tif(session->should_stop) " + slash + nl
        + "\t{ " + slash + nl
        + "\t\tsession->quit_reason = CHIAKI_QUIT_REASON_STOPPED; " + slash + nl
        + "\t\tQUIT(quit_label); " + slash + nl
        + "\t} } while(0)"
    )
    check_after = (
        "#define CHECK_STOP(quit_label) do { " + slash + nl
        + "\tif(session->should_stop) " + slash + nl
        + "\t{ " + slash + nl
        + "\t\tif(session->quit_reason == CHIAKI_QUIT_REASON_NONE) " + slash + nl
        + "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_STOPPED; " + slash + nl
        + "\t\tQUIT(quit_label); " + slash + nl
        + "\t} } while(0)"
    )
    replace_once(chiaki_session, check_before, check_after, "preserve PSN failure reason on stop")

    # Check the registration worker result, distinguish timeout from a user stop,
    # and never join its callback while holding session->state_mutex.
    replace_once(
        chiaki_session,
        "\t\tchiaki_regist_start(&regist, session->log, &info, regist_cb, session);\n"
        "\t\tchiaki_cond_timedwait_pred(&session->state_cond, &session->state_mutex, 10000, session_check_state_pred_regist, session);\n"
        "\t\tchiaki_regist_stop(&regist);\n"
        "\t\tchiaki_regist_fini(&regist);\n"
        "\t\tCHECK_STOP(quit);\n",
        "\t\tChiakiErrorCode regist_start_err = chiaki_regist_start(&regist, session->log, &info, regist_cb, session);\n"
        "\t\tif(regist_start_err != CHIAKI_ERR_SUCCESS)\n"
        "\t\t{\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t{\n"
        "\t\t\t\tchar reason[160];\n"
        "\t\t\t\tsnprintf(reason, sizeof(reason), \"PSN registration worker failed to start: %s\", chiaki_error_string(regist_start_err));\n"
        "\t\t\t\tsession->quit_reason_str = strdup(reason);\n"
        "\t\t\t}\n"
        "\t\t\tQUIT(quit);\n"
        "\t\t}\n"
        "\t\tChiakiErrorCode regist_wait_err = chiaki_cond_timedwait_pred(&session->state_cond, &session->state_mutex, SESSION_EXPECT_PSN_REGIST_MS, session_check_state_pred_regist, session);\n"
        "\t\tif(regist_wait_err == CHIAKI_ERR_TIMEOUT && !session->psn_regist_succeeded && !session->should_stop && !session->ctrl_failed)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"PSN registration timed out after %u ms\", SESSION_EXPECT_PSN_REGIST_MS);\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN registration timed out waiting for the console\");\n"
        "\t\t\tsession->should_stop = true;\n"
        "\t\t}\n"
        "\t\tchiaki_mutex_unlock(&session->state_mutex);\n"
        "\t\tchiaki_regist_stop(&regist);\n"
        "\t\tchiaki_regist_fini(&regist);\n"
        "\t\tchiaki_mutex_lock(&session->state_mutex);\n"
        "\t\tCHECK_STOP(quit);\n",
        "bounded and mutex-safe PSN registration wait",
    )

    # A failed/canceled registration callback must not erase a more specific
    # timeout or intentional stop reason.
    replace_once(
        chiaki_session,
        "\t\tcase CHIAKI_REGIST_EVENT_TYPE_FINISHED_CANCELED:\n"
        "\t\t\tCHIAKI_LOGI(session->log, \"PSN regist was canceled, exiting...\");\n"
        "\t\t\tchiaki_mutex_lock(&session->state_mutex);\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tsession->should_stop = true;\n"
        "\t\t\tchiaki_mutex_unlock(&session->state_mutex);\n"
        "\t\t\tchiaki_cond_signal(&session->state_cond);\n"
        "\t\t\tbreak;\n",
        "\t\tcase CHIAKI_REGIST_EVENT_TYPE_FINISHED_CANCELED:\n"
        "\t\t\tCHIAKI_LOGI(session->log, \"PSN regist was canceled, exiting...\");\n"
        "\t\t\tchiaki_mutex_lock(&session->state_mutex);\n"
        "\t\t\tif(session->quit_reason == CHIAKI_QUIT_REASON_NONE)\n"
        "\t\t\t\tsession->quit_reason = session->should_stop ? CHIAKI_QUIT_REASON_STOPPED : CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tif(session->quit_reason == CHIAKI_QUIT_REASON_PSN_REGIST_FAILED && !session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN registration was canceled before completion\");\n"
        "\t\t\tsession->should_stop = true;\n"
        "\t\t\tchiaki_mutex_unlock(&session->state_mutex);\n"
        "\t\t\tchiaki_cond_signal(&session->state_cond);\n"
        "\t\t\tbreak;\n",
        "preserve PSN registration cancellation semantics",
    )
    replace_once(
        chiaki_session,
        "\t\tcase CHIAKI_REGIST_EVENT_TYPE_FINISHED_FAILED:\n"
        "\t\t\tCHIAKI_LOGI(session->log, \"PSN regist failed, exiting...\");\n"
        "\t\t\tchiaki_mutex_lock(&session->state_mutex);\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tsession->should_stop = true;\n"
        "\t\t\tchiaki_mutex_unlock(&session->state_mutex);\n"
        "\t\t\tchiaki_cond_signal(&session->state_cond);\n",
        "\t\tcase CHIAKI_REGIST_EVENT_TYPE_FINISHED_FAILED:\n"
        "\t\t\tCHIAKI_LOGI(session->log, \"PSN regist failed, exiting...\");\n"
        "\t\t\tchiaki_mutex_lock(&session->state_mutex);\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_PSN_REGIST_FAILED;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN registration failed during the console handshake\");\n"
        "\t\t\tsession->should_stop = true;\n"
        "\t\t\tchiaki_mutex_unlock(&session->state_mutex);\n"
        "\t\t\tchiaki_cond_signal(&session->state_cond);\n",
        "PSN registration failure reason",
    )

    # A holepunch session cannot fall back to the LAN/TCP path if its control
    # RUDP socket could not be initialized; fail at the real point of failure.
    replace_once(
        chiaki_session,
        "\t\tif(!session->rudp)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"Initializing rudp failed\");\n"
        "\t\t\tCHECK_STOP(quit);\n"
        "\t\t}\n",
        "\t\tif(!session->rudp)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"Initializing PSN control RUDP failed\");\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN control socket could not initialize RUDP\");\n"
        "\t\t\tQUIT(quit);\n"
        "\t\t}\n",
        "fail fast when PSN RUDP socket initialization fails",
    )

    # Assign stage-specific causes to PSN control/data startup failures that
    # previously jumped to the quit label with CHIAKI_QUIT_REASON_NONE.
    replace_once(
        chiaki_session,
        "\terr = chiaki_ctrl_start(&session->ctrl);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t\tQUIT(quit);\n",
        "\terr = chiaki_ctrl_start(&session->ctrl);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t{\n"
        "\t\tsession->quit_reason = CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED;\n"
        "\t\tif(!session->quit_reason_str)\n"
        "\t\t{\n"
        "\t\t\tchar reason[160];\n"
        "\t\t\tsnprintf(reason, sizeof(reason), \"PSN control channel failed to start: %s\", chiaki_error_string(err));\n"
        "\t\t\tsession->quit_reason_str = strdup(reason);\n"
        "\t\t}\n"
        "\t\tQUIT(quit);\n"
        "\t}\n",
        "control channel start error",
    )
    replace_once(
        chiaki_session,
        "\terr = chiaki_senkusha_init(&senkusha, session);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t\tQUIT(quit_ctrl);\n",
        "\terr = chiaki_senkusha_init(&senkusha, session);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t{\n"
        "\t\tsession->quit_reason = CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED;\n"
        "\t\tif(!session->quit_reason_str)\n"
        "\t\t\tsession->quit_reason_str = strdup(\"PSN MTU negotiation could not be initialized\");\n"
        "\t\tQUIT(quit_ctrl);\n"
        "\t}\n",
        "Senkusha initialization error",
    )
    replace_once(
        chiaki_session,
        "\t\tChiakiErrorCode err = holepunch_session_create_offer(session->holepunch_session);\n"
        "\t\tif (err != CHIAKI_ERR_SUCCESS)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"!! Failed to create offer msg for data connection\");\n"
        "\t\t\tCHECK_STOP(quit_ctrl);\n"
        "\t\t}\n",
        "\t\tChiakiErrorCode err = holepunch_session_create_offer(session->holepunch_session);\n"
        "\t\tif (err != CHIAKI_ERR_SUCCESS)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"Failed to create PSN data connection offer: %s\", chiaki_error_string(err));\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_STREAM_CONNECTION_UNKNOWN;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN data connection offer could not be created\");\n"
        "\t\t\tQUIT(quit_ctrl);\n"
        "\t\t}\n",
        "PSN data offer failure",
    )
    replace_once(
        chiaki_session,
        "\t\terr = chiaki_holepunch_session_punch_hole(session->holepunch_session, CHIAKI_HOLEPUNCH_PORT_TYPE_DATA);\n"
        "\t\tif (err != CHIAKI_ERR_SUCCESS)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"!! Failed to punch hole for data connection.\");\n"
        "\t\t\tQUIT(quit_ctrl);\n"
        "\t\t}\n",
        "\t\terr = chiaki_holepunch_session_punch_hole(session->holepunch_session, CHIAKI_HOLEPUNCH_PORT_TYPE_DATA);\n"
        "\t\tif (err != CHIAKI_ERR_SUCCESS)\n"
        "\t\t{\n"
        "\t\t\tCHIAKI_LOGE(session->log, \"PSN data holepunch failed: %s\", chiaki_error_string(err));\n"
        "\t\t\tsession->quit_reason = CHIAKI_QUIT_REASON_STREAM_CONNECTION_UNKNOWN;\n"
        "\t\t\tif(!session->quit_reason_str)\n"
        "\t\t\t\tsession->quit_reason_str = strdup(\"PSN data connection could not be established\");\n"
        "\t\t\tQUIT(quit_ctrl);\n"
        "\t\t}\n",
        "PSN data holepunch failure",
    )
    replace_once(
        chiaki_session,
        "\terr = chiaki_ecdh_init(&session->ecdh);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t{\n"
        "\t\tCHIAKI_LOGE(session->log, \"Session failed to initialize ECDH\");\n"
        "\t\tQUIT(quit_ctrl);\n"
        "\t}\n",
        "\terr = chiaki_ecdh_init(&session->ecdh);\n"
        "\tif(err != CHIAKI_ERR_SUCCESS)\n"
        "\t{\n"
        "\t\tCHIAKI_LOGE(session->log, \"Session failed to initialize ECDH: %s\", chiaki_error_string(err));\n"
        "\t\tsession->quit_reason = CHIAKI_QUIT_REASON_STREAM_CONNECTION_UNKNOWN;\n"
        "\t\tif(!session->quit_reason_str)\n"
        "\t\t\tsession->quit_reason_str = strdup(\"Remote Play media handshake could not be initialized\");\n"
        "\t\tQUIT(quit_ctrl);\n"
        "\t}\n",
        "ECDH initialization error",
    )

    # Never emit the ambiguous NONE/0 quit event. This catch-all is deliberately
    # last: specific code paths above retain their original Chiaki error reason.
    replace_once(
        chiaki_session,
        "\nquit:\n\n\tCHIAKI_LOGI(session->log, \"Session has quit\");\n",
        "\nquit:\n\n"
        "\tif(session->quit_reason == CHIAKI_QUIT_REASON_NONE)\n"
        "\t{\n"
        "\t\tCHIAKI_LOGE(session->log, \"Session exited without a mapped quit reason; inspect the preceding handshake stage\");\n"
        "\t\tsession->quit_reason = CHIAKI_QUIT_REASON_CTRL_UNKNOWN;\n"
        "\t\tif(!session->quit_reason_str)\n"
        "\t\t\tsession->quit_reason_str = strdup(\"Remote Play handshake ended before the control channel was established\");\n"
        "\t}\n"
        "\tCHIAKI_LOGI(session->log, \"Session has quit\");\n",
        "nonzero fallback reason for unclassified session exits",
    )

    # The PSN registration path has its own RUDP INIT/COOKIE exchange in
    # regist.c. 3.8.5 instrumented the later session request but missed this
    # earlier exchange, which is the first one a PSN-only connection performs.
    regist_source = root / "chiaki-ng/lib/src/regist.c"
    replace_once(
        regist_source,
        "CHIAKI_LOGE(regist->log, \"REGIST - Failed to init rudp\");",
        "CHIAKI_LOGE(regist->log, \"REGIST - Failed to init rudp: %s\", chiaki_error_string(err));",
        "PSN registration RUDP INIT diagnostic",
    )
    replace_once(
        regist_source,
        "CHIAKI_LOGE(regist->log, \"REGIST - Failed to pass rudp cookie\");",
        "CHIAKI_LOGE(regist->log, \"REGIST - Failed to pass rudp cookie: %s\", chiaki_error_string(err));",
        "PSN registration RUDP COOKIE diagnostic",
    )
    replace_once(
        regist_source,
        "CHIAKI_LOGE(regist->log, \"Regist eventually failed\");",
        "CHIAKI_LOGE(regist->log, \"Regist eventually failed: %s\", chiaki_error_string(err));",
        "PSN registration response diagnostic",
    )
    regist_updated = regist_source.read_text(encoding="utf-8")
    assert "REGIST - Failed to init rudp: %s" in regist_updated
    assert "REGIST - Failed to pass rudp cookie: %s" in regist_updated

    chiaki_source = chiaki_session.read_text(encoding="utf-8")
    assert "PSN RUDP INIT failed: %s" in chiaki_source
    assert "PSN RUDP COOKIE failed: %s" in chiaki_source
    assert "CHIAKI_QUIT_REASON_CTRL_CONNECT_FAILED" in chiaki_source
    for expected in [
        "SESSION_EXPECT_PSN_REGIST_MS    60000",
        "PSN registration timed out waiting for the console",
        "PSN control channel failed to start: %s",
        "PSN data connection could not be established",
        "Remote Play handshake ended before the control channel was established",
        "if(session->quit_reason == CHIAKI_QUIT_REASON_NONE)",
    ]:
        assert expected in chiaki_source, f"Missing PSN recovery guard: {expected}"

    updated = app.read_text(encoding="utf-8")
    for expected in [
        "LAN_CONNECT_STALL_MS 20000u",
        "PSN_CONNECT_STALL_MS 75000u",
        "CONNECT_HARD_TIMEOUT_MS 90000u",
        "static void conn_attempt_mark(void)",
        "static void connect_watch_tick(void)",
        "fall_back_to_psn(\"local connection timed out\")",
        "session_stop(); /* for PSN this requests cancellation of its detached setup worker */",
        "connect_watch_tick();",
    ]:
        assert expected in updated, f"Missing connection recovery guard: {expected}"
    assert updated.count("conn_attempt_mark();") >= 4
    regist_start = chiaki_source.index("ChiakiErrorCode regist_start_err =")
    regist_wait = chiaki_source.index("ChiakiErrorCode regist_wait_err =", regist_start)
    regist_unlock = chiaki_source.index("chiaki_mutex_unlock(&session->state_mutex);", regist_wait)
    regist_stop = chiaki_source.index("chiaki_regist_stop(&regist);", regist_unlock)
    regist_join = chiaki_source.index("chiaki_regist_fini(&regist);", regist_stop)
    regist_relock = chiaki_source.index("chiaki_mutex_lock(&session->state_mutex);", regist_join)
    assert regist_start < regist_wait < regist_unlock < regist_stop < regist_join < regist_relock
    assert "regist_wait_err == CHIAKI_ERR_TIMEOUT" in chiaki_source
    assert "chiaki_regist_start(&regist, session->log, &info, regist_cb, session);" in chiaki_source
    print("Play PSN recovery: 60-second bounded registration wait, callback-safe worker join, preserved quit reasons, and concrete RUDP diagnostics.")


if __name__ == "__main__":
    main()
