#!/usr/bin/env python3
"""Keep the NDL decoder profile identical to the codec negotiated with the console."""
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
        raise SystemExit("usage: patch-stream-profile.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # This shared, platform-independent helper is used by both the Chiaki
    # negotiation and the NDL decoder setup. The host regression suite tests it.
    profile = root / "src/chiaki/stream_profile.h"
    profile.write_text(
        """/* One source of truth for the codec the console can actually send.
 * PS4 Remote Play is H.264/SDR. PS5 supports the selected H.264/H.265/HDR profile.
 * Older webOS NDL v1 implementations also require H.264/SDR. */
#ifndef PS_STREAM_PROFILE_H
#define PS_STREAM_PROFILE_H

#include "../config/config.h"

static inline stream_settings_t stream_profile_effective(
        const stream_settings_t *requested, bool ps5, bool h264_only) {
    stream_settings_t effective = *requested;

    if (!ps5 || h264_only) {
        effective.codec = CODEC_H264;
        effective.hdr = false;
    } else if (effective.hdr || effective.codec == CODEC_H265_HDR) {
        effective.codec = CODEC_H265_HDR;
        effective.hdr = true;
    } else if (effective.codec == CODEC_H264) {
        effective.hdr = false;
    } else {
        effective.codec = CODEC_H265;
        effective.hdr = false;
    }
    return effective;
}

#endif
""",
        encoding="utf-8",
    )

    session = root / "src/chiaki/session_real.c"
    replace_once(
        session,
        '#include "../media/pacer.h"\n',
        '#include "../media/pacer.h"\n#include "stream_profile.h"\n',
        "shared stream profile include",
    )

    old_profile = """/* the video profile both the LAN and the PSN path build */
static void fill_video_profile(ChiakiConnectInfo *info, const config_host_t *host, const stream_settings_t *stream) {
    ChiakiVideoResolutionPreset res =
        stream->width <= 1280 ? CHIAKI_VIDEO_RESOLUTION_PRESET_720p : CHIAKI_VIDEO_RESOLUTION_PRESET_1080p;
    chiaki_connect_video_profile_preset(&info->video_profile, res,
                                        stream->fps >= 60 ? CHIAKI_VIDEO_FPS_PRESET_60 : CHIAKI_VIDEO_FPS_PRESET_30);
    info->video_profile.bitrate = (unsigned int)stream->bitrate_kbps;
    /* a PS4 does not stream H.265 (chiaki-ng always decodes PS4 as H.264); only a PS5 takes the setting.
     * HDR is negotiated when the HDR switch is on or the codec is H.265 HDR (both mean HDR10 on a PS5). */
    ChiakiCodec codec;
    if (!host->is_ps5 || ndl_h264_only()) codec = CHIAKI_CODEC_H264; /* a v1 media TV has no H.265 */
    else if (stream->hdr || stream->codec == CODEC_H265_HDR) codec = CHIAKI_CODEC_H265_HDR;
    else codec = (ChiakiCodec)stream->codec;
    if (ndl_h264_only() && (stream->hdr || stream->codec != CODEC_H264)) {
        static bool told;
        if (!told) {
            told = true;
            log_event(LOG_WARN, "NDL", "this TV's media API has no H.265 or HDR: the session uses H.264 SDR");
        }
    }
    info->video_profile.codec = codec;
}"""
    new_profile = """/* The negotiated profile and the hardware decoder must use the same effective codec. */
static void fill_video_profile(ChiakiConnectInfo *info, const config_host_t *host, const stream_settings_t *stream) {
    stream_settings_t effective = stream_profile_effective(stream, host->is_ps5, ndl_h264_only());
    ChiakiVideoResolutionPreset res =
        effective.width <= 1280 ? CHIAKI_VIDEO_RESOLUTION_PRESET_720p : CHIAKI_VIDEO_RESOLUTION_PRESET_1080p;
    chiaki_connect_video_profile_preset(&info->video_profile, res,
                                        effective.fps >= 60 ? CHIAKI_VIDEO_FPS_PRESET_60 : CHIAKI_VIDEO_FPS_PRESET_30);
    info->video_profile.bitrate = (unsigned int)effective.bitrate_kbps;
    info->video_profile.codec = (ChiakiCodec)effective.codec;
    if (effective.codec != stream->codec || effective.hdr != stream->hdr)
        log_msg("stream: console=%s requested codec=%d HDR=%d; negotiated codec=%d HDR=%d",
                host->is_ps5 ? "PS5" : "PS4", (int)stream->codec, stream->hdr,
                (int)effective.codec, effective.hdr);
}"""
    replace_once(session, old_profile, new_profile, "console-effective Chiaki profile")

    old_media = """static void media_begin(const stream_settings_t *stream) {
    ndl_open(stream); /* best effort: real on the TV, a stub otherwise */
    chiaki_opus_decoder_init(&g_opus, &g_log);
    chiaki_opus_decoder_set_cb(&g_opus, opus_settings_cb, opus_frame_cb, NULL);
    chiaki_opus_decoder_get_sink(&g_opus, &g_opus_sink);
    pacer_reset(&g_vpace);
    g_frame_ms = 1000.0 / (stream->fps > 0 ? stream->fps : 60);
    SDL_AtomicSet(&g_av_delay_ms, 0);
    g_audio_refill = true;
    g_video_feed = feeder_start("chiaki-video", VIDEO_SLOTS, video_feed_cb, NULL);
    g_audio_feed = feeder_start("chiaki-audio", AUDIO_SLOTS, audio_feed_cb, NULL);
    if (!g_video_feed || !g_audio_feed) log_msg("media: feeder thread failed, decoding on the receive thread");
    if (g_lock) SDL_LockMutex(g_lock);
    memset(&g_stats, 0, sizeof(g_stats));
    g_stats.vbuf_max = g_stats.abuf_max_ms = -1;
    if (g_lock) SDL_UnlockMutex(g_lock);
}"""
    new_media = """static bool media_begin(const stream_settings_t *stream, const config_host_t *host) {
    stream_settings_t effective = stream_profile_effective(stream, host->is_ps5, ndl_h264_only());
    const char *codec = effective.codec == CODEC_H264 ? "H.264" :
                        effective.codec == CODEC_H265_HDR ? "H.265 HDR" : "H.265";
    log_msg("media: opening %s decoder for %s at %dx%d/%d fps",
            codec, host->is_ps5 ? "PS5" : "PS4", effective.width, effective.height, effective.fps);
    if (!ndl_open(&effective)) {
        log_event(LOG_ERR, "NDL", "Hardware media pipeline did not initialize; refusing to start a blank stream");
        return false;
    }
    chiaki_opus_decoder_init(&g_opus, &g_log);
    chiaki_opus_decoder_set_cb(&g_opus, opus_settings_cb, opus_frame_cb, NULL);
    chiaki_opus_decoder_get_sink(&g_opus, &g_opus_sink);
    pacer_reset(&g_vpace);
    g_frame_ms = 1000.0 / (effective.fps > 0 ? effective.fps : 60);
    SDL_AtomicSet(&g_av_delay_ms, 0);
    g_audio_refill = true;
    g_video_feed = feeder_start("chiaki-video", VIDEO_SLOTS, video_feed_cb, NULL);
    g_audio_feed = feeder_start("chiaki-audio", AUDIO_SLOTS, audio_feed_cb, NULL);
    if (!g_video_feed || !g_audio_feed) log_msg("media: feeder thread failed, decoding on the receive thread");
    if (g_lock) SDL_LockMutex(g_lock);
    memset(&g_stats, 0, sizeof(g_stats));
    g_stats.vbuf_max = g_stats.abuf_max_ms = -1;
    if (g_lock) SDL_UnlockMutex(g_lock);
    return true;
}"""
    replace_once(session, old_media, new_media, "effective NDL media startup")

    replace_once(
        session,
        "static bool session_begin(const stream_settings_t *stream) {\n"
        "    media_begin(stream);\n",
        "static bool session_begin(const stream_settings_t *stream, const config_host_t *host) {\n"
        "    if (!media_begin(stream, host)) {\n"
        "        ndl_close(); /* release a partially initialized DirectMedia instance */\n"
        "        chiaki_session_fini(&g_session);\n"
        "        return false;\n"
        "    }\n",
        "fail-fast hardware decoder startup",
    )
    replace_once(
        session,
        "if (!session_begin(stream)) return false;",
        "if (!session_begin(stream, host)) return false;",
        "LAN session effective profile",
    )
    replace_once(
        session,
        "if (!session_begin(&job->stream)) {",
        "if (!session_begin(&job->stream, &job->host)) {",
        "PSN session effective profile",
    )

    app = root / "src/app.c"
    replace_once(
        app,
        "bool app_stream_h264_only(void) { return session_media_h264_only(); }",
        "bool app_stream_h264_only(void) {\n"
        "    int target = g_conn == CONN_IDLE ? g_selected : g_conn_host;\n"
        "    const app_host_t *host = app_host(target);\n"
        "    return session_media_h264_only() || (host && !host->ps5);\n"
        "}",
        "PS4-aware Stream settings capability",
    )

    app_h = root / "src/app.h"
    replace_once(
        app_h,
        "/* true on a TV whose media API plays H.264 SDR only (webOS 4): Settings > Stream offers no other codec */",
        "/* true when the selected/active console or this TV's media API is limited to H.264 SDR */",
        "Stream capability API documentation",
    )

    settings = root / "src/ui/home_settings.c"
    replace_once(
        settings,
        "    /* a webOS 4 TV's media API has no H.265 and no HDR: one option, and the caption says why */\n",
        "    /* PS4 Remote Play and legacy webOS NDL v1 are H.264/SDR only. */\n",
        "PS4 codec capability explanation",
    )
    replace_once(
        settings,
        "h264 ? \\\"H.264 only: this TV's media API has no H.265 or HDR\\\"",
        'h264 ? "H.264 only: this console or TV decoder requires H.264/SDR"',
        "accurate H.264-only settings caption",
    )

    # Final source invariants catch future drift between the console profile and NDL.
    session_source = session.read_text(encoding="utf-8")
    app_source = app.read_text(encoding="utf-8")
    assert "stream_profile_effective(stream, host->is_ps5, ndl_h264_only())" in session_source
    assert "ndl_open(&effective)" in session_source
    assert "static bool session_begin(const stream_settings_t *stream, const config_host_t *host)" in session_source
    assert "session_begin(stream, host)" in session_source
    assert "session_begin(&job->stream, &job->host)" in session_source
    assert "return session_media_h264_only() || (host && !host->ps5);" in app_source
    print("Play stream profile: PS4/PS5 codec negotiation and NDL initialization now share one tested effective profile.")


if __name__ == "__main__":
    main()
