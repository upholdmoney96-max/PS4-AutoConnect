#!/usr/bin/env python3
"""Add low-latency stereo EQ controls and wired-network balanced defaults to the native webOS app."""
from __future__ import annotations
import sys
from pathlib import Path

def replace_once(root: Path, rel: str, old: str, new: str) -> None:
    p = root / rel
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        raise RuntimeError(f"{rel}: expected one patch anchor, found {n}: {old[:90]!r}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

def translate_literals(root: Path, rel: str, mapping: dict[str, str]) -> None:
    p = root / rel
    s = p.read_text(encoding="utf-8")
    for before, after in mapping.items():
        s = s.replace('"' + before + '"', '"' + after + '"')
    p.write_text(s, encoding="utf-8")

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-audio-controls.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # Persistent settings; older config files remain valid and receive these defaults.
    replace_once(root, "src/config/config.h",
        "typedef struct {\n    bool rumble;   /* the console's rumble reaches the pad */\n    bool touchpad; /* touches on the pad's touchpad reach the console (its click always does) */\n} input_settings_t;\n",
        "typedef struct {\n    bool rumble;   /* the console's rumble reaches the pad */\n    bool touchpad; /* touches on the pad's touchpad reach the console (its click always does) */\n} input_settings_t;\n\ntypedef struct {\n    int bass_db;    /* low shelf, -6..+6 dB */\n    int treble_db;  /* high shelf, -6..+6 dB */\n    int volume_pct; /* app-only level, 50..100%; TV master volume stays in webOS */\n} audio_settings_t;\n")
    replace_once(root, "src/config/config.h",
        "typedef struct {\n    stream_settings_t stream;\n    input_settings_t input;\n    session_settings_t session;\n    debug_settings_t debug;\n} config_t;\n",
        "typedef struct {\n    stream_settings_t stream;\n    input_settings_t input;\n    audio_settings_t audio;\n    session_settings_t session;\n    debug_settings_t debug;\n} config_t;\n")

    replace_once(root, "src/config/config.c",
        ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false },",
        ".stream = { .codec = CODEC_H265, .width = 1920, .height = 1080, .fps = 60, .bitrate_kbps = 15000, .hdr = false },")
    replace_once(root, "src/config/config.c",
        ".input = { .rumble = true, .touchpad = true }, .session = { .sleep_on_disconnect = false }",
        ".input = { .rumble = true, .touchpad = true }, .audio = { .bass_db = 0, .treble_db = 0, .volume_pct = 100 }, .session = { .sleep_on_disconnect = false }")
    replace_once(root, "src/config/config.c",
        '    put_int(f, "stream.smooth_ms", c->stream.smooth_ms);\n',
        '    put_int(f, "stream.smooth_ms", c->stream.smooth_ms);\n'
        '    put_int(f, "audio.bass_db", c->audio.bass_db);\n'
        '    put_int(f, "audio.treble_db", c->audio.treble_db);\n'
        '    put_int(f, "audio.volume_pct", c->audio.volume_pct);\n')
    replace_once(root, "src/config/config.c",
        '    else if (!strcmp(k, "stream.smooth_ms")) get_int(v, 0, 300, &s->smooth_ms);\n',
        '    else if (!strcmp(k, "stream.smooth_ms")) get_int(v, 0, 300, &s->smooth_ms);\n'
        '    else if (!strcmp(k, "audio.bass_db")) get_int(v, -6, 6, &g_config.audio.bass_db);\n'
        '    else if (!strcmp(k, "audio.treble_db")) get_int(v, -6, 6, &g_config.audio.treble_db);\n'
        '    else if (!strcmp(k, "audio.volume_pct")) get_int(v, 50, 100, &g_config.audio.volume_pct);\n')
    replace_once(root, "src/config/config.c",
        '    if (s->fps != 30 && s->fps != 60) s->fps = g_defaults.stream.fps;\n',
        '    if (s->fps != 30 && s->fps != 60) s->fps = g_defaults.stream.fps;\n'
        '    if (g_config.audio.bass_db < -6) g_config.audio.bass_db = -6;\n'
        '    if (g_config.audio.bass_db > 6) g_config.audio.bass_db = 6;\n'
        '    if (g_config.audio.treble_db < -6) g_config.audio.treble_db = -6;\n'
        '    if (g_config.audio.treble_db > 6) g_config.audio.treble_db = 6;\n'
        '    if (g_config.audio.volume_pct < 50) g_config.audio.volume_pct = 50;\n'
        '    if (g_config.audio.volume_pct > 100) g_config.audio.volume_pct = 100;\n')

    # NDL processes decoded 48 kHz S16LE stereo directly on its existing audio feeder thread.
    # The EQ is sample-by-sample and introduces no added queue, sleep, or resampling stage.
    replace_once(root, "src/media/ndl.h",
        "bool ndl_push_audio(const uint8_t *pcm, size_t len, int64_t pts_us); /* S16LE stereo */\n",
        "void ndl_set_audio_settings(const audio_settings_t *settings); /* lock-free settings update; applies live */\n"
        "bool ndl_push_audio(int16_t *pcm, size_t len, int64_t pts_us); /* in-place S16LE stereo EQ + output */\n")
    replace_once(root, "src/media/ndl.c",
        "#include <dlfcn.h>\n#include <stdlib.h>\n#include <string.h>\n",
        "#include <dlfcn.h>\n#include <stdlib.h>\n#include <string.h>\n#include <SDL.h>\n")
    replace_once(root, "src/media/ndl.c",
        "static struct {\n    bool initialized, loaded;\n    uint64_t loaded_ms;\n    bool video_error_logged, audio_error_logged;\n} g;\n",
        "static struct {\n    bool initialized, loaded;\n    uint64_t loaded_ms;\n    bool video_error_logged, audio_error_logged;\n} g;\n\n"
        "/* SDL atomics let the UI change EQ/level while the audio feeder runs, without locking it. */\n"
        "static SDL_atomic_t g_audio_bass_db, g_audio_treble_db, g_audio_volume_pct;\n"
        "static float g_audio_bass_lp[2], g_audio_treble_lp[2];\n"
        "static const float g_audio_db_gain[13] = {\n"
        "    0.501187f, 0.562341f, 0.630957f, 0.707946f, 0.794328f, 0.891251f,\n"
        "    1.000000f, 1.122018f, 1.258925f, 1.412538f, 1.584893f, 1.778279f, 1.995262f\n"
        "};\n\n"
        "void ndl_set_audio_settings(const audio_settings_t *s) {\n"
        "    if (!s) return;\n"
        "    int bass = s->bass_db, treble = s->treble_db, volume = s->volume_pct;\n"
        "    if (bass < -6) bass = -6;\n"
        "    if (bass > 6) bass = 6;\n"
        "    if (treble < -6) treble = -6;\n"
        "    if (treble > 6) treble = 6;\n"
        "    if (volume < 50) volume = 50;\n"
        "    if (volume > 100) volume = 100;\n"
        "    SDL_AtomicSet(&g_audio_bass_db, bass);\n"
        "    SDL_AtomicSet(&g_audio_treble_db, treble);\n"
        "    SDL_AtomicSet(&g_audio_volume_pct, volume);\n"
        "}\n")
    replace_once(root, "src/media/ndl.c",
        "bool ndl_open(const stream_settings_t *stream) {\n    if (g.loaded) return true;\n    if (!stream || !api_load()) return false;\n",
        "bool ndl_open(const stream_settings_t *stream) {\n"
        "    if (g.loaded) return true;\n"
        "    if (!stream || !api_load()) return false;\n"
        "    memset(g_audio_bass_lp, 0, sizeof(g_audio_bass_lp));\n"
        "    memset(g_audio_treble_lp, 0, sizeof(g_audio_treble_lp));\n")
    replace_once(root, "src/media/ndl.c",
        "bool ndl_push_audio(const uint8_t *pcm, size_t len, int64_t pts_us) {\n"
        "    (void)pts_us;\n"
        "    if (!g.loaded || !pcm || !len) return false;\n"
        "    int r = g_api.kind == NDL_V1\n"
        "                ? ndl_v1_audio_play(pcm, (unsigned int)len)\n"
        "                : g_api.api.audio_play((void *)pcm, (unsigned int)len, (long long)(now_ms() - g.loaded_ms));\n",
        "bool ndl_push_audio(int16_t *pcm, size_t len, int64_t pts_us) {\n"
        "    (void)pts_us;\n"
        "    if (!g.loaded || !pcm || len < 2 * sizeof(int16_t)) return false;\n"
        "    int bass_db = SDL_AtomicGet(&g_audio_bass_db);\n"
        "    int treble_db = SDL_AtomicGet(&g_audio_treble_db);\n"
        "    int volume_pct = SDL_AtomicGet(&g_audio_volume_pct);\n"
        "    if (volume_pct <= 0) volume_pct = 100; /* safe default before the first UI/config update */\n"
        "    if (bass_db != 0 || treble_db != 0 || volume_pct != 100) {\n"
        "        float bg = g_audio_db_gain[bass_db + 6];\n"
        "        float tg = g_audio_db_gain[treble_db + 6];\n"
        "        float master = (float)volume_pct / 100.0f;\n"
        "        size_t samples = len / sizeof(int16_t);\n"
        "        for (size_t i = 0; i < samples; i++) {\n"
        "            unsigned ch = (unsigned)(i & 1u);\n"
        "            float x = (float)pcm[i];\n"
        "            /* 180 Hz low shelf and ~5 kHz high shelf; states persist across 10 ms Opus frames. */\n"
        "            g_audio_bass_lp[ch] += 0.0233f * (x - g_audio_bass_lp[ch]);\n"
        "            g_audio_treble_lp[ch] += 0.4800f * (x - g_audio_treble_lp[ch]);\n"
        "            float low = g_audio_bass_lp[ch];\n"
        "            float high = x - g_audio_treble_lp[ch];\n"
        "            float y = (x + (bg - 1.0f) * low + (tg - 1.0f) * high) * master;\n"
        "            if (y > 32767.0f) y = 32767.0f;\n"
        "            else if (y < -32768.0f) y = -32768.0f;\n"
        "            pcm[i] = (int16_t)y;\n"
        "        }\n"
        "    } else {\n"
        "        /* Neutral/default output bypasses DSP; clear state before EQ is enabled again. */\n"
        "        memset(g_audio_bass_lp, 0, sizeof(g_audio_bass_lp));\n"
        "        memset(g_audio_treble_lp, 0, sizeof(g_audio_treble_lp));\n"
        "    }\n"
        "    int r = g_api.kind == NDL_V1\n"
        "                ? ndl_v1_audio_play(pcm, (unsigned int)len)\n"
        "                : g_api.api.audio_play((void *)pcm, (unsigned int)len, (long long)(now_ms() - g.loaded_ms));\n")
    replace_once(root, "src/media/ndl.c",
        "bool ndl_available(void) { return false; }\n",
        "bool ndl_available(void) { return false; }\n"
        "void ndl_set_audio_settings(const audio_settings_t *settings) { (void)settings; }\n")
    replace_once(root, "src/media/ndl.c",
        "bool ndl_push_audio(const uint8_t *pcm, size_t len, int64_t pts_us) {\n"
        "    (void)pcm;\n    (void)len;\n    (void)pts_us;\n",
        "bool ndl_push_audio(int16_t *pcm, size_t len, int64_t pts_us) {\n"
        "    (void)pcm;\n        (void)len;\n        (void)pts_us;\n")

    replace_once(root, "src/chiaki/session_real.c",
        "static void media_begin(const stream_settings_t *stream) {\n    ndl_open(stream);",
        "static void media_begin(const stream_settings_t *stream) {\n    ndl_set_audio_settings(&config_get()->audio);\n    ndl_open(stream);")
    replace_once(root, "src/chiaki/session_real.c",
        "    ndl_push_audio((const uint8_t *)buf, samples_count * g_audio_channels * sizeof(int16_t), 0);",
        "    ndl_push_audio(buf, samples_count * g_audio_channels * sizeof(int16_t), 0);")

    # Add a focused Audio settings tile; it is navigable with the TV remote / gamepad.
    replace_once(root, "src/ui/home_internal.h",
        "enum { SET_STREAM, SET_PAD, SET_ACCOUNT, SET_LOG, SET_ABOUT, SET__N };",
        "enum { SET_STREAM, SET_PAD, SET_ACCOUNT, SET_LOG, SET_ABOUT, SET_AUDIO, SET__N };")
    replace_once(root, "src/ui/home_settings.c",
        '#include "../log.h"\n',
        '#include "../log.h"\n#include "../media/ndl.h"\n')
    replace_once(root, "src/ui/home_settings.c",
        'static const char *const g_names[SET__N] = { "Transmissão", "Controle", "Minha Conta PSN", "Registros", "Sobre o app" };\n'
        'static const uint32_t g_tints[SET__N] = { 0x1d4f9c, 0x58308f, 0x0e6b78, 0x334055, 0x27406a };\n',
        'static const char *const g_names[SET__N] = { "Transmissão", "Controle", "Minha Conta PSN", "Registros", "Sobre o app", "Áudio" };\n'
        'static const uint32_t g_tints[SET__N] = { 0x1d4f9c, 0x58308f, 0x0e6b78, 0x334055, 0x27406a, 0x245b91 };\n')
    replace_once(root, "src/ui/home_settings.c",
        'static const char *const g_smooth_opts[] = { "Off", "100 ms", "150 ms", "200 ms" };\n',
        'static const char *const g_smooth_opts[] = { "Off", "100 ms", "150 ms", "200 ms" };\n'
        'static const char *const g_audio_profile_opts[] = { "Original", "Game", "Cinema", "Voice", "Custom" };\n')
    replace_once(root, "src/ui/home_settings.c",
        '    lv_obj_t *about_ver, *about_net;                                   /* About */\n',
        '    lv_obj_t *about_ver, *about_net;                                   /* About */\n'
        '    lv_obj_t *audio_big, *audio_note;                                 /* Audio summary */\n')
    replace_once(root, "src/ui/home_settings.c",
        '    { "Equilibrado", 1920, 1080, 60, 15000 },',
        '    { "Equilibrado", 1920, 1080, 60, 15000 },')
    anchor = 'static void build_pad(void) {\n'
    audio_code = r'''
/* ---------- low-latency audio profiles ---------- */
static int audio_profile_index(const audio_settings_t *a) {
    if (a->bass_db == 0 && a->treble_db == 0) return 0;
    if (a->bass_db == 2 && a->treble_db == 1) return 1;
    if (a->bass_db == 3 && a->treble_db == 2) return 2;
    if (a->bass_db == -3 && a->treble_db == 4) return 3;
    return 4;
}

static const char *audio_profile_name(int i) {
    return i >= 0 && i < 5 ? g_audio_profile_opts[i] : "Custom";
}

static void audio_profile_apply(audio_settings_t *a, int i) {
    switch (i) {
        case 0: a->bass_db = 0;  a->treble_db = 0; break;
        case 1: a->bass_db = 2;  a->treble_db = 1; break;
        case 2: a->bass_db = 3;  a->treble_db = 2; break;
        case 3: a->bass_db = -3; a->treble_db = 4; break;
        default: return; /* Custom is a label for manual settings, not a reset */
    }
}

static void refresh_audio(void);

static void build_audio(void) {
    audio_settings_t *a = &config_get()->audio;
    row_seg(add_row(SET_AUDIO, "Sound profile", "Choose the tone for your game"),
            g_audio_profile_opts, 5, audio_profile_index(a), 150);
    prow_t *bass = add_row(SET_AUDIO, "Bass", "Low frequencies");
    bass->kind = ROW_METER;
    ctl_meter_create(&bass->meter, bass->row, 190, -6, 6, a->bass_db, "%+d dB");
    lv_obj_align(bass->meter.box, LV_ALIGN_RIGHT_MID, -36, 0);
    prow_t *treble = add_row(SET_AUDIO, "Treble", "High frequencies");
    treble->kind = ROW_METER;
    ctl_meter_create(&treble->meter, treble->row, 190, -6, 6, a->treble_db, "%+d dB");
    lv_obj_align(treble->meter.box, LV_ALIGN_RIGHT_MID, -36, 0);
    prow_t *volume = add_row(SET_AUDIO, "App volume", "Digital level before the TV output");
    volume->kind = ROW_METER;
    ctl_meter_create(&volume->meter, volume->row, 190, 50, 100, a->volume_pct, "%d%%");
    lv_obj_align(volume->meter.box, LV_ALIGN_RIGHT_MID, -36, 0);

    lv_obj_t *c = summary(SET_AUDIO, "NATIVE TV AUDIO");
    g.audio_big = ctl_label(c, FONT_HERO, COL_TEXT, "Stereo 48 kHz");
    lv_obj_set_pos(g.audio_big, 0, 42);
    g.audio_note = ctl_label(c, FONT_CAPTION, COL_MUTED, "");
    lv_obj_set_width(g.audio_note, SUM_CW);
    lv_label_set_long_mode(g.audio_note, LV_LABEL_LONG_WRAP);
    lv_obj_set_pos(g.audio_note, 0, 136);
    refresh_audio();
}

static void refresh_audio(void) {
    audio_settings_t *a = &config_get()->audio;
    if (g.nrows[SET_AUDIO] >= 4) {
        ctl_seg_select(&g.rows[SET_AUDIO][0].seg, audio_profile_index(a));
        ctl_meter_set(&g.rows[SET_AUDIO][1].meter, a->bass_db);
        ctl_meter_set(&g.rows[SET_AUDIO][2].meter, a->treble_db);
        ctl_meter_set(&g.rows[SET_AUDIO][3].meter, a->volume_pct);
    }
    if (g.audio_note)
        lv_label_set_text_fmt(g.audio_note,
            "Profile: %s\nBass: %+d dB   Treble: %+d dB\nApp level: %d%%\nStereo PCM 48 kHz. Master volume is controlled by the TV.",
            audio_profile_name(audio_profile_index(a)), a->bass_db, a->treble_db, a->volume_pct);
}

static void audio_apply(int row, int value) {
    audio_settings_t *a = &config_get()->audio;
    if (row == 0) audio_profile_apply(a, value);
    else if (row == 1) a->bass_db = LV_CLAMP(-6, value, 6);
    else if (row == 2) a->treble_db = LV_CLAMP(-6, value, 6);
    else if (row == 3) a->volume_pct = LV_CLAMP(50, value, 100);
    app_settings_changed();
}

'''
    # ensure function is added before the controller builder
    replace_once(root, "src/ui/home_settings.c", anchor, audio_code + anchor)

    replace_once(root, "src/ui/home_settings.c",
        '    build_stream();\n    build_pad();\n',
        '    build_stream();\n    build_pad();\n    build_audio();\n')
    replace_once(root, "src/ui/home_settings.c",
        'void home_settings_refresh(void) {\n    refresh_stream();\n    refresh_pad();\n',
        'void home_settings_refresh(void) {\n    refresh_stream();\n    refresh_pad();\n    refresh_audio();\n    ndl_set_audio_settings(&config_get()->audio);\n')
    replace_once(root, "src/ui/home_settings.c",
        '            if (panel == SET_STREAM) stream_apply(row, s);\n',
        '            if (panel == SET_STREAM) stream_apply(row, s);\n            if (panel == SET_AUDIO) audio_apply(row, s);\n')
    replace_once(root, "src/ui/home_settings.c",
        '            if (panel == SET_STREAM) stream_apply(row, r->meter.val);\n',
        '            if (panel == SET_STREAM) stream_apply(row, r->meter.val);\n            if (panel == SET_AUDIO) audio_apply(row, r->meter.val);\n')
    replace_once(root, "src/ui/home_settings.c",
        '    refresh_stream();\n    home_values_changed();\n}\n\nbool home_settings_key',
        '    if (panel == SET_STREAM) refresh_stream();\n'
        '    if (panel == SET_AUDIO) {\n'
        '        refresh_audio();\n'
        '        ndl_set_audio_settings(&config_get()->audio);\n'
        '    }\n'
        '    home_values_changed();\n'
        '}\n\nbool home_settings_key')
    replace_once(root, "src/ui/home_settings.c",
        '        case SET_ABOUT: return "Versão, rede e diagnósticos";\n',
        '        case SET_ABOUT: return "Versions, network, diagnostics";\n'
        '        case SET_AUDIO:\n'
        '            snprintf(buf, sizeof(buf), "%s" BULLET "%+d/%+d dB", audio_profile_name(audio_profile_index(&config_get()->audio)),\n'
        '                     config_get()->audio.bass_db, config_get()->audio.treble_db);\n'
        '            return buf;\n')

    # Give the new tile a recognizable symbol and keep host UI tests in step with it.
    replace_once(root, "src/ui/home.c",
        'static const char *const sym[SET__N] = { LV_SYMBOL_VIDEO, "", "", LV_SYMBOL_LIST, "" };',
        'static const char *const sym[SET__N] = { LV_SYMBOL_VIDEO, "", "", LV_SYMBOL_LIST, "", LV_SYMBOL_VOLUME_MID };')
    replace_once(root, "tests/host/harness.c",
        'config_load() && c->stream.bitrate_kbps == 15000 && c->stream.fps == 60',
        'config_load() && c->stream.bitrate_kbps == 15000 && c->stream.fps == 60')
    replace_once(root, "tests/host/harness.c",
        'st->width == 1920 && st->height == 1080 && st->bitrate_kbps == 15000',
        'st->width == 1920 && st->height == 1080 && st->bitrate_kbps == 15000')
    replace_once(root, "tests/host/harness.c",
        '!config_get()->stream.custom && config_get()->stream.bitrate_kbps == 15000',
        '!config_get()->stream.custom && config_get()->stream.bitrate_kbps == 15000')
    replace_once(root, "tests/host/harness.c",
        'static const char *const panels[] = { "settings-stream", "settings-controller", "settings-account", "settings-log",\n'
        '                                          "settings-about" };\n'
        '    bool enters = true;\n'
        '    char name[64];\n'
        '    for (int p = 0; p < 5; p++) {',
        'static const char *const panels[] = { "settings-stream", "settings-controller", "settings-account", "settings-log",\n'
        '                                          "settings-about", "settings-audio" };\n'
        '    bool enters = true;\n'
        '    char name[64];\n'
        '    for (int p = 0; p < 6; p++) {')
    replace_once(root, "tests/host/harness.c",
        '        if (p == 4) break; /* About has nothing to focus */',
        '        if (p == 4) continue; /* About has nothing to focus */')
    replace_once(root, "tests/host/harness.c",
        '    expect(home_index() == 3, "LEFT walks the settings row");',
        """    expect(home_index() == 4, "LEFT walks the settings row");

    /* Audio profile, custom EQ and persistence. */
    key(SDLK_RIGHT); /* Audio */
    key(SDLK_DOWN);  /* enter the Audio panel */
    audio_settings_t *audio = &config_get()->audio;
    key(SDLK_RIGHT); /* Original -> Game */
    bool game_profile = audio->bass_db == 2 && audio->treble_db == 1;
    key(SDLK_DOWN);  /* Bass */
    key(SDLK_LEFT);  /* customize bass */
    bool custom_profile = audio->bass_db == 1 && audio->treble_db == 1;
    pad_btn(0x132);  /* leave the panel */
    pump(1000);      /* save the audio profile */
    config_load();
    expect(game_profile && custom_profile && config_get()->audio.bass_db == 1 &&
               config_get()->audio.treble_db == 1 && config_get()->audio.volume_pct == 100,
           "Audio: presets, manual EQ and saved settings work");
    key(SDLK_LEFT); /* back to About for the remaining navigation test */
""")


    translate_literals(root, "src/ui/home_settings.c", {
        "Audio": "Áudio",
        "Sound profile": "Perfil de som",
        "Choose the tone for your game": "Escolha o perfil sonoro do jogo",
        "Original": "Original",
        "Game": "Jogo",
        "Cinema": "Cinema",
        "Voice": "Voz",
        "Custom": "Personalizado",
        "Bass": "Graves",
        "Low frequencies": "Frequências graves",
        "Treble": "Agudos",
        "High frequencies": "Frequências agudas",
        "App volume": "Volume do aplicativo",
        "Digital level before the TV output": "Nível digital antes da saída da TV",
        "NATIVE TV AUDIO": "ÁUDIO NATIVO DA TV",
        "Stereo 48 kHz": "Estéreo 48 kHz",
        "Profile: %s\nBass: %+d dB   Treble: %+d dB\nApp level: %d%%\nStereo PCM 48 kHz. Master volume is controlled by the TV.": "Perfil: %s\nGraves: %+d dB   Agudos: %+d dB\nVolume do app: %d%%\nPCM estéreo 48 kHz. O volume principal é controlado pela TV.",
        "Versions, network, diagnostics": "Versão, rede e diagnósticos",
    })

    # The settings tile must have four rows at most (MAX_ROWS=5); preserve that invariant.
    check = (root / "src/ui/home_settings.c").read_text(encoding="utf-8")
    assert "build_audio();" in check and "SET_AUDIO" in check
    assert check.count('add_row(SET_AUDIO,') == 4
    print("Audio EQ/profile panel + persistent settings + live NDL DSP applied.")
    print("Wired-stream balanced default: 1080p60 / H.264 on PS4 / 15 Mbps / HDR off.")

if __name__ == "__main__":
    main()
