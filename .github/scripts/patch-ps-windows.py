#!/usr/bin/env python3
"""Apply the PS Windows Edition branding and conservative defaults to chiaki-ng.

The upstream source is pinned by the build workflow. The patch is intentionally
fail-fast: a changed upstream anchor stops the build rather than silently
shipping a partially branded or incorrectly configured binary.
"""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()

def replace_once(rel: str, old: str, new: str) -> None:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"Required upstream file is missing: {rel}")
    data = path.read_text(encoding="utf-8")
    if new in data and old not in data:
        return
    count = data.count(old)
    if count != 1:
        raise SystemExit(
            f"Unexpected upstream source in {rel}: expected one anchor, found {count}: {old!r}"
        )
    path.write_text(data.replace(old, new, 1), encoding="utf-8", newline="\n")

# Isolate user settings from upstream Chiaki/chiaki-ng installations.
replace_once("gui/src/main.cpp",
             'QGuiApplication::setOrganizationName("Chiaki");',
             'QGuiApplication::setOrganizationName("PS");')
replace_once("gui/src/main.cpp",
             'QGuiApplication::setApplicationName("Chiaki");',
             'QGuiApplication::setApplicationName("PS");')
replace_once("gui/src/main.cpp",
             'QGuiApplication::setApplicationDisplayName("chiaki-ng");',
             'QGuiApplication::setApplicationDisplayName("PS — Remote Play");')
replace_once("gui/src/main.cpp",
             'QGuiApplication::setDesktopFileName("chiaki-ng");',
             'QGuiApplication::setDesktopFileName("PS");')
replace_once("gui/src/main.cpp",
             'SDL_SetHint(SDL_HINT_APP_NAME, "chiaki-ng");',
             'SDL_SetHint(SDL_HINT_APP_NAME, "PS");')
replace_once("gui/src/main.cpp",
             'QGuiApplication::setApplicationDisplayName(QString("chiaki-ng:%1").arg(settings.GetCurrentProfile()));',
             'QGuiApplication::setApplicationDisplayName(QString("PS — %1").arg(settings.GetCurrentProfile()));')

# The upstream Windows helper still hard-codes MINGW64 in one install path.
replace_once("scripts/build-libplacebo-windows.sh",
             "meson setup --prefix /mingw64",
             "meson setup --prefix /ucrt64")
replace_once("scripts/deploy-windows-msys2.sh",
             '"$msys_prefix/mingw64/bin"',
             '"$msys_prefix/bin"')

# The HD Graphics 4600 generation is not a safe Vulkan-first target.
# OpenGL is an officially supported renderer in chiaki-ng and is our
# compatibility-first default; users can change it later in Settings.
replace_once("gui/src/settings.cpp",
             'static const RenderBackend render_backend_default = RenderBackend::Vulkan;',
             'static const RenderBackend render_backend_default = RenderBackend::OpenGL;')

# Prefer the lower-cost renderer preset on the notebook's integrated GPU.
replace_once("gui/src/settings.cpp",
             'static const PlaceboPreset placebo_preset_default = PlaceboPreset::HighQuality;',
             'static const PlaceboPreset placebo_preset_default = PlaceboPreset::Fast;')

# Keep the requested PS4 Pro stream profile at 1080p. The upstream FPS
# default is already 60 FPS; changing only the resolution default preserves
# the user's explicit FPS selection and does not reduce stream quality.
replace_once("gui/src/settings.cpp",
             'static const ChiakiVideoResolutionPreset resolution_default_ps4 = CHIAKI_VIDEO_RESOLUTION_PRESET_720p;',
             'static const ChiakiVideoResolutionPreset resolution_default_ps4 = CHIAKI_VIDEO_RESOLUTION_PRESET_1080p;')

# The Intel HD Graphics 4600 in the target notebook can expose D3D11VA, but
# its legacy driver path may produce green/corrupted H.264 frames during the
# hardware-frame transfer to the renderer. Prefer FFmpeg software decoding for
# a clean, predictable baseline; hardware decoders remain selectable in Settings.
replace_once("gui/src/settings.cpp",
             'return settings.value("settings/hw_decoder", "auto").toString();',
             'return settings.value("settings/hw_decoder", "none").toString();')

# Preserve FFmpeg's upstream threading strategy. The forced slice-thread path
# is disabled after connection instability on the target Intel HD 4600 notebook.

# "none" is the UI sentinel for software decoding. Convert it to an empty
# device name before StreamSession passes the value into FFmpeg.
replace_once("gui/src/qmlbackend.cpp",
             "QStringList availableDecoders = settings_qml->availableDecoders();",
             """QStringList availableDecoders = settings_qml->availableDecoders();
    if (session_info.hw_decoder == "none")
        session_info.hw_decoder.clear();""")

# If a selected hardware decoder cannot initialize, retry the session once with
# FFmpeg software decoding. This is especially important for older Intel drivers
# where D3D11VA may be advertised but fail during decoder startup.
replace_once("gui/src/qmlbackend.cpp",
             """    try {
        session = new StreamSession(session_info, this);
    } catch (const Exception &e) {
        emit error(tr("Stream failed"), tr("Failed to initialize Stream Session: %1").arg(e.what()));
        return;
    }""",
             """    try {
        session = new StreamSession(session_info, this);
    } catch (const Exception &e) {
        if (!session_info.hw_decoder.isEmpty()) {
            const QString failed_decoder = session_info.hw_decoder;
            qCWarning(chiakiGui) << "Hardware decoder" << failed_decoder
                                 << "failed to initialize:" << e.what()
                                 << "- retrying with software decoding";
            session_info.hw_decoder.clear();
            session_info.hw_device_ctx = nullptr;
            try {
                session = new StreamSession(session_info, this);
            } catch (const Exception &fallback_error) {
                emit error(tr("Stream failed"),
                           tr("Hardware decoder %1 failed: %2\\nSoftware fallback failed: %3")
                               .arg(failed_decoder, e.what(), fallback_error.what()));
                return;
            }
        } else {
            emit error(tr("Stream failed"), tr("Failed to initialize Stream Session: %1").arg(e.what()));
            return;
        }
    }""")

# Protect the video receive callback from an allocation failure under memory
# pressure instead of dereferencing a null AVPacket pointer.
replace_once("lib/src/ffmpegdecoder.c",
             "\tAVPacket *packet = av_packet_alloc();\n\tpacket->data = buf;",
             "\tAVPacket *packet = av_packet_alloc();\n\tif(!packet)\n\t{\n\t\tCHIAKI_LOGE(decoder->log, \"Failed to allocate AVPacket\");\n\t\tchiaki_mutex_unlock(&decoder->mutex);\n\t\treturn false;\n\t}\n\tpacket->data = buf;")

# Improve UDP burst tolerance without changing Takion's advertised flow-control
# window. The OS socket buffer is best-effort and falls back to smaller sizes.
replace_once("lib/src/takion.c",
             "#define TAKION_A_RWND 0x19000",
             """#define TAKION_A_RWND 0x19000
#define TAKION_SOCKET_RCVBUF_TARGET (4 * 1024 * 1024)""")

replace_once("lib/src/takion.c",
             "#define TAKION_AV_VIDEO_REORDER_QUEUE_SIZE_EXP 6 // => 64 entries",
             "#define TAKION_AV_VIDEO_REORDER_QUEUE_SIZE_EXP 7 // => 128 entries")
replace_once("lib/src/takion.c",
             "#define TAKION_AV_REORDER_TIMEOUT_US 16000 // ~1 frame at 60fps",
             "#define TAKION_AV_REORDER_TIMEOUT_US 18000 // slightly over one 60fps frame for LAN/Wi-Fi jitter")

replace_once("lib/src/takion.c",
             """static ChiakiErrorCode takion_read_extra_sock_messages(ChiakiTakion *takion);

CHIAKI_EXPORT ChiakiErrorCode chiaki_takion_connect""",
             """static ChiakiErrorCode takion_read_extra_sock_messages(ChiakiTakion *takion);

static void takion_configure_socket_receive_buffer(ChiakiTakion *takion)
{
    static const int candidates[] = {
        TAKION_SOCKET_RCVBUF_TARGET,
        2 * 1024 * 1024,
        1024 * 1024,
        TAKION_A_RWND
    };

    for (size_t i = 0; i < sizeof(candidates) / sizeof(candidates[0]); i++) {
        const int requested = candidates[i];
        if (setsockopt(takion->sock, SOL_SOCKET, SO_RCVBUF,
                       (const CHIAKI_SOCKET_BUF_TYPE)&requested,
                       sizeof(requested)) == 0) {
            CHIAKI_LOGI(takion->log,
                        "Takion UDP receive buffer requested: %d bytes (advertised window remains %u bytes)",
                        requested, (unsigned int)takion->a_rwnd);
            return;
        }
    }

    // Do not fail a stream solely because a platform refuses a larger buffer.
    CHIAKI_LOGW(takion->log,
                "Takion could not change SO_RCVBUF; keeping the operating system default");
}

CHIAKI_EXPORT ChiakiErrorCode chiaki_takion_connect""")

# Patch the borrowed PSN socket and the locally-created UDP socket separately.
replace_once("lib/src/takion.c",
             """\\t\\terr = takion_read_extra_sock_messages(takion);
\\t\\tif(err != CHIAKI_ERR_SUCCESS && err != CHIAKI_ERR_TIMEOUT)
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion had problem reading extra messages from socket using PSN Connection with error: " CHIAKI_SOCKET_ERROR_FMT, CHIAKI_SOCKET_ERROR_VALUE);
\\t\\t\\tgoto error_sock;
\\t\\t}
\\t\\tconst int rcvbuf_val = takion->a_rwnd;
\\t\\tint r = setsockopt(takion->sock, SOL_SOCKET, SO_RCVBUF, (const CHIAKI_SOCKET_BUF_TYPE)&rcvbuf_val, sizeof(rcvbuf_val));
\\t\\tif(r < 0)
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion failed to setsockopt SO_RCVBUF: " CHIAKI_SOCKET_ERROR_FMT, CHIAKI_SOCKET_ERROR_VALUE);
\\t\\t\\tret = CHIAKI_ERR_NETWORK;
\\t\\t\\tgoto error_sock;
\\t\\t}""",
             """\\t\\terr = takion_read_extra_sock_messages(takion);
\\t\\tif(err != CHIAKI_ERR_SUCCESS && err != CHIAKI_ERR_TIMEOUT)
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion had problem reading extra messages from socket using PSN Connection with error: " CHIAKI_SOCKET_ERROR_FMT, CHIAKI_SOCKET_ERROR_VALUE);
\\t\\t\\tgoto error_sock;
\\t\\t}
\\t\\ttakion_configure_socket_receive_buffer(takion);
\\t\\tint r;""")

replace_once("lib/src/takion.c",
             """\\t\\tif(CHIAKI_SOCKET_IS_INVALID(takion->sock))
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion failed to create socket");
\\t\\t\\tret = CHIAKI_ERR_NETWORK;
\\t\\t\\tgoto error_pipe;
\\t\\t}
\\t\\tconst int rcvbuf_val = takion->a_rwnd;
\\t\\tint r = setsockopt(takion->sock, SOL_SOCKET, SO_RCVBUF, (const CHIAKI_SOCKET_BUF_TYPE)&rcvbuf_val, sizeof(rcvbuf_val));
\\t\\tif(r < 0)
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion failed to setsockopt SO_RCVBUF: " CHIAKI_SOCKET_ERROR_FMT, CHIAKI_SOCKET_ERROR_VALUE);
\\t\\t\\tret = CHIAKI_ERR_NETWORK;
\\t\\t\\tgoto error_sock;
\\t\\t}""",
             """\\t\\tif(CHIAKI_SOCKET_IS_INVALID(takion->sock))
\\t\\t{
\\t\\t\\tCHIAKI_LOGE(takion->log, "Takion failed to create socket");
\\t\\t\\tret = CHIAKI_ERR_NETWORK;
\\t\\t\\tgoto error_pipe;
\\t\\t}
\\t\\ttakion_configure_socket_receive_buffer(takion);
\\t\\tint r;""")

# Avoid a realloc/copy for every received UDP datagram. The handler owns the
# allocation and carries the actual received length separately.
replace_once("lib/src/takion.c",
             """\t\tuint8_t *resized_buf = realloc(buf, received_size);
\t\tif(!resized_buf)
\t\t{
\t\t\tfree(buf);
\t\t\tcontinue;
\t\t}
\t\ttakion_handle_packet(takion, resized_buf, received_size);""",
             """\t\t// The handler takes ownership of the full receive allocation.
\t\t// No shrinking realloc is needed because received_size is separate.
\t\ttakion_handle_packet(takion, buf, received_size);""")

# Protect packet-loss accounting from concurrent reads by the congestion-control
# worker; the old sequence counter updates were outside the shared mutex.
replace_once("lib/src/packetstats.c",
             """CHIAKI_EXPORT void chiaki_packet_stats_push_seq(ChiakiPacketStats *stats, ChiakiSeqNum16 seq_num)
{
	stats->seq_received++;
	if(chiaki_seq_num_16_gt(seq_num, stats->seq_max))
		stats->seq_max = seq_num;
}""",
             """CHIAKI_EXPORT void chiaki_packet_stats_push_seq(ChiakiPacketStats *stats, ChiakiSeqNum16 seq_num)
{
	chiaki_mutex_lock(&stats->mutex);
	stats->seq_received++;
	if(chiaki_seq_num_16_gt(seq_num, stats->seq_max))
		stats->seq_max = seq_num;
	chiaki_mutex_unlock(&stats->mutex);
}""")

# Migrate older PS installations from the previous "auto" default to software.
# Do not overwrite an explicit decoder choice made by the user.
replace_once("gui/src/settings.cpp",
             "MigrateSettings(&settings);",
             """MigrateSettings(&settings);
    if (!settings.contains("settings/hw_decoder") ||
        settings.value("settings/hw_decoder").toString() == "auto")
        settings.setValue("settings/hw_decoder", "none");""")

# Recover cleanly after packet/FEC loss on the stream. The upstream 1.10.1
# receiver can request a fresh IDR frame instead of leaving damaged macroblocks
# visible until the next natural keyframe.
replace_once("gui/include/settings.h",
             'settings.value("settings/idr_on_fec_failure", false).toBool()',
             'settings.value("settings/idr_on_fec_failure", true).toBool()')

replace_once("gui/src/qml/SettingsDialog.qml",
             """                        Label {
                            Layout.alignment: Qt.AlignRight
                            text: qsTr("(Unchecked)")
                        }

                        Label {
                            Layout.alignment: Qt.AlignRight
                            text: qsTr("Show Stream Stats During Gameplay")""",
             """                        Label {
                            Layout.alignment: Qt.AlignRight
                            text: qsTr("(Enabled by default)")
                        }

                        Label {
                            Layout.alignment: Qt.AlignRight
                            text: qsTr("Show Stream Stats During Gameplay")""")

# Make settings persistence observable and verify QSettings reported no write error.
replace_once("gui/include/settings.h",
             "\t\tvoid Sync();",
             "        bool Sync();")
replace_once("gui/src/settings.cpp",
             """void Settings::Sync()
{
	settings.sync();
	default_settings.sync();
	placebo_settings.sync();
}""",
             """bool Settings::Sync()
{
	settings.sync();
	default_settings.sync();
	placebo_settings.sync();
	return settings.status() == QSettings::NoError
	    && default_settings.status() == QSettings::NoError
	    && placebo_settings.status() == QSettings::NoError;
}""")
replace_once("gui/include/qmlsettings.h",
             "    Q_INVOKABLE void deleteRegisteredHost(int index);",
             """    Q_INVOKABLE bool saveSettings();
    Q_INVOKABLE void deleteRegisteredHost(int index);""")
replace_once("gui/src/qmlsettings.cpp",
             "void QmlSettings::setSettings(Settings *new_settings)",
             """bool QmlSettings::saveSettings()
{
    return settings && settings->Sync();
}

void QmlSettings::setSettings(Settings *new_settings)""")

# Give the save action enough room to display its label instead of the
# generic options icon used by other compact dialogs.
replace_once("gui/src/qml/DialogView.qml",
             "                Layout.preferredWidth: 100",
             "                Layout.preferredWidth: okButton.text.length > 0 ? 300 : 100")
replace_once("gui/src/qml/DialogView.qml",
             '                icon.source: "qrc:/icons/options.svg";',
             '                icon.source: okButton.text.length > 0 ? "" : "qrc:/icons/options.svg";')
replace_once("gui/src/qml/DialogView.qml",
             "                font.pixelSize: 25",
             "                font.pixelSize: okButton.text.length > 0 ? 16 : 25")
replace_once("gui/src/qml/DialogView.qml",
             "                icon.width: 50",
             "                icon.width: okButton.text.length > 0 ? 0 : 50")

# The dialog reports whether the settings were actually flushed to disk.
replace_once("gui/src/qml/SettingsDialog.qml",
             '    buttonVisible: false',
             """    buttonVisible: true
    buttonText: qsTr("SALVAR CONFIGURAÇÕES")
    onAccepted: {
        if (Chiaki.settings.saveSettings()) {
            dialog.header = qsTr("Configurações salvas com sucesso.")
            dialog.buttonText = qsTr("SALVO")
        } else {
            dialog.header = qsTr("Falha ao gravar as configurações. Tente novamente.")
            dialog.buttonText = qsTr("TENTAR NOVAMENTE")
        }
    }""")

# Replace visible product wording in QML only. C++ types and the upstream
# Qt module name are deliberately kept intact to avoid breaking imports.
qml_root = ROOT / "gui/src/qml"
for qml in qml_root.rglob("*.qml"):
    data = qml.read_text(encoding="utf-8")
    updated = data.replace("chiaki-ng", "PS")
    if updated != data:
        qml.write_text(updated, encoding="utf-8", newline="\n")

# Product metadata embedded in the Windows executable.
rc = ROOT / "gui/chiaking.rc.in"
if rc.exists():
    data = rc.read_text(encoding="utf-8")
    data = data.replace('"chiaki-ng"', '"PS Remote Play"')
    data = data.replace('"chiaki"', '"PS"')
    rc.write_text(data, encoding="utf-8", newline="\n")

# Inno Setup installer: distinct AppId, folder, shortcuts, and product name.
iss_path = ROOT / "scripts/chiaki-ng.iss"
if not iss_path.is_file():
    raise SystemExit("Required upstream installer script is missing: scripts/chiaki-ng.iss")
iss = iss_path.read_text(encoding="utf-8")
iss = iss.replace('#define MyAppName "chiaki-ng"', '#define MyAppName "PS"')
iss = iss.replace('#define MyAppPublisher "Street Pea"', '#define MyAppPublisher "PS Project"')
iss = iss.replace('#define MyAppURL "https://chiaki-ng.github.io/chiaki-ng/"',
                  '#define MyAppURL "https://github.com/upholdmoney96-max/PS4-AutoConnect"')
iss = iss.replace('#define MyAppPath "..\\chiaki-ng-Win"', '#define MyAppPath "..\\PS-Windows"')
iss = iss.replace('AppId={{A329DCDE-074D-4C82-959A-3CFAC9A26B1F}',
                  'AppId={{9F7E3B6A-4D1C-4C8A-9A21-6F8D2C0E5174}')
iss = iss.replace('ArchitecturesAllowed=x64compatible', 'ArchitecturesAllowed=x64')
iss = iss.replace('ArchitecturesInstallIn64BitMode=x64compatible', 'ArchitecturesInstallIn64BitMode=x64')
iss = iss.replace('OutputBaseFilename=chiaki-ng-windows-installer',
                  'OutputBaseFilename=PS-Windows-x64-Setup')
if 'AppId={{9F7E3B6A-4D1C-4C8A-9A21-6F8D2C0E5174}' not in iss:
    raise SystemExit("Could not isolate the PS Windows installer AppId")
iss_path.write_text(iss, encoding="utf-8", newline="\n")

# Original PS monogram. It is not the Sony PlayStation logo.
logo = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1688ff"/><stop offset="1" stop-color="#0647b8"/></linearGradient></defs>
<rect x="22" y="22" width="468" height="468" rx="112" fill="#080d19"/>
<rect x="25" y="25" width="462" height="462" rx="108" fill="none" stroke="#24334f" stroke-width="6"/>
<circle cx="256" cy="238" r="166" fill="url(#g)"/>
<circle cx="256" cy="238" r="145" fill="#0a1222"/>
<path d="M170 150h103c52 0 79 27 79 72s-29 72-79 72h-48v76h-55V150zm55 48v48h46c18 0 27-8 27-24s-9-24-27-24h-46z" fill="#f4f8ff"/>
<path d="M346 317c-20 23-49 36-88 36-29 0-58-7-82-21l24-43c18 10 37 16 58 16 19 0 29-5 29-14 0-8-7-12-38-19-49-11-68-27-68-57 0-35 31-59 81-59 28 0 53 6 75 18l-22 43c-17-9-34-14-52-14-17 0-26 5-26 13 0 8 8 12 38 18 49 10 69 26 69 58 0 16-6 30-18 41z" fill="#1688ff" opacity=".95"/>
<text x="256" y="448" text-anchor="middle" fill="#dce8ff" font-family="Segoe UI,Arial,sans-serif" font-size="31" font-weight="700" letter-spacing="9">REMOTE PLAY</text>
</svg>
"""
for rel in ("gui/res/chiaking.svg", "gui/res/chiaking-logo.svg",
            "gui/res/chiaking-logo-white.svg", "gui/res/chiaki.svg"):
    p = ROOT / rel
    if not p.exists():
        raise SystemExit(f"Expected icon resource not found: {rel}")
    p.write_text(logo, encoding="utf-8", newline="\n")

# Generate a small PNG-in-ICO icon using the standard library (no Pillow).
# This keeps the Windows installer and executable icon aligned with the PS UI.
import struct, zlib
W = H = 128
pixels = bytearray()
for y in range(H):
    pixels.append(0)  # PNG filter: None
    for x in range(W):
        dx, dy = x - 63.5, y - 63.5
        r = (dx*dx + dy*dy) ** 0.5
        if r < 57:
            if r > 51:
                rgba = (32, 136, 255, 255)
            else:
                # dark center with a blue PS monogram formed by broad diagonal bars
                blue = ((35 <= x <= 48 and 30 <= y <= 90) or
                        (35 <= y <= 43 and 35 <= x <= 87) or
                        (76 <= y <= 85 and 35 <= x <= 87) or
                        (35 <= x <= 87 and 77 <= y <= 89 and y < 85))
                rgba = (18, 112, 232, 255) if blue else (9, 16, 30, 255)
        else:
            rgba = (0, 0, 0, 0)
        pixels.extend((rgba[0], rgba[1], rgba[2], rgba[3]))
def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
png = (b"\x89PNG\r\n\x1a\n" +
       chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)) +
       chunk(b"IDAT", zlib.compress(bytes(pixels), 9)) +
       chunk(b"IEND", b""))
ico = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22) + png
(ROOT / "gui/chiaking.ico").write_bytes(ico)


# PS Windows UI and pinless automatic registration customization.
import re
main_qml = ROOT / "gui/src/qml/Main.qml"
main_data = main_qml.read_text(encoding="utf-8")

def replace_qml_once(old: str, new: str) -> None:
    global main_data
    count = main_data.count(old)
    if count != 1:
        raise SystemExit(f"Unexpected Main.qml anchor: expected one match, found {count}: {old[:100]!r}")
    main_data = main_data.replace(old, new, 1)

def replace_qml_block(start_anchor: str, end_anchor: str, replacement: str = "") -> None:
    global main_data
    if main_data.count(start_anchor) != 1 or main_data.count(end_anchor) != 1:
        raise SystemExit(f"Unexpected Main.qml block anchors: {start_anchor!r}")
    a = main_data.index(start_anchor)
    b = main_data.index(end_anchor, a + len(start_anchor))
    if b < a:
        raise SystemExit(f"Invalid Main.qml block boundaries: {start_anchor!r}")
    main_data = main_data[:a] + replacement + main_data[b:]

# The PS MainView template has no stored-console-PIN keyboard shortcut.

# Replace the two-mode registration path with automatic PSN registration only.
replace_qml_block(
    "    function autoRegister(auto, host, ps5) {",
    "    function openDisplaySettings() {",
    "    function autoRegister() {\n        Chiaki.autoRegister();\n    }\n\n"
)

# Remove manual-IP and saved-console-PIN dialog entry points.
replace_qml_block("    function showRegistDialog(host, ps5) {", "    function showSettingsDialog() {")
replace_qml_block("    function showManualHostDialog() {", "    function showConfirmDialog(")
replace_qml_block("    function showConsolePinDialog(consoleIndex) {", "    function showSteamShortcutDialog(")

old_registration_handler = """        function onRegistDialogRequested(host, ps5, duid) {
            if(!duid)
                showRegistDialog(host, ps5);
            else
            {
                if(ps5)
                    root.showConfirmDialog(qsTr("Registration Type"), qsTr("Would you like to use automatic registration?"), () => root.autoRegister(true, host, ps5), () => root.autoRegister(false, host, ps5))
                else
                    root.showConfirmDialog(qsTr("Registration Type"), qsTr("Would you like to use automatic registration (must be main PS4 console registered to your PSN)?"), () => root.autoRegister(true, host, ps5), () => root.autoRegister(false, host, ps5))
            }
        }"""
new_registration_handler = """        function onRegistDialogRequested(host, ps5, duid) {
            if (!Chiaki.settings.psnRefreshToken || !Chiaki.settings.psnAccountId) {
                root.showConfirmDialog(
                    qsTr("Vincular conta PlayStation Network"),
                    qsTr("Para fazer o primeiro vínculo sem código, conecte sua conta PSN uma única vez. No PS4, ele precisa estar definido como seu PS4 principal."),
                    () => root.showPSNTokenDialog(false, false)
                );
                return;
            }

            if (!duid) {
                Chiaki.refreshPsnToken();
                root.showInfoDialog(
                    qsTr("Sincronizando consoles"),
                    qsTr("O console foi encontrado na rede local. A lista da PSN está sendo atualizada para habilitar o vínculo automático sem código. Quando a sincronização terminar, selecione o console novamente.")
                );
                return;
            }

            root.autoRegister();
        }"""
replace_qml_once(old_registration_handler, new_registration_handler)

def remove_qml_component(identifier: str) -> None:
    global main_data
    pattern = r"    Component \{\n        id: " + re.escape(identifier) + r".*?(?=\n    Component \{)"
    main_data, count = re.subn(pattern, "", main_data, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"Could not remove QML component {identifier}; matches={count}")

remove_qml_component("manualHostDialogComponent")
remove_qml_component("consolePinDialogComponent")
remove_qml_component("registDialogComponent")

main_qml.write_text(main_data, encoding="utf-8", newline="\n")

# Add a visible, explicit action after the redirect URL is pasted in the
# external-browser PSN flow. The button triggers the existing accepted handler,
# which calls Chiaki.initPsnAuth(url.text.trim(), ...).
psn_token_dialog = ROOT / "gui/src/qml/PSNTokenDialog.qml"
if not psn_token_dialog.is_file():
    raise SystemExit("Required PSNTokenDialog.qml is missing")
psn_token_data = psn_token_dialog.read_text(encoding="utf-8")
psn_button_anchor = """        Item {
            Dialog {
                id: logDialog"""
psn_button = """        C.Button {
            id: connectPsnUrlButton
            visible: linkgrid.visible
            enabled: url.text.trim().length > 0
            text: qsTr("CONECTAR E CRIAR TOKEN")
            Layout.columnSpan: 2
            Layout.fillWidth: true
            onClicked: dialog.accept()
        }

        Item {
            Dialog {
                id: logDialog"""
if "id: connectPsnUrlButton" not in psn_token_data:
    if psn_token_data.count(psn_button_anchor) != 1:
        raise SystemExit("Unexpected PSNTokenDialog.qml anchor for connect button")
    psn_token_data = psn_token_data.replace(psn_button_anchor, psn_button, 1)
    psn_token_dialog.write_text(psn_token_data, encoding="utf-8", newline="\n")

# Use the independent PS home screen instead of the inherited Chiaki host list.
from shutil import copyfile
repo_root = Path(__file__).resolve().parents[2]
ui_source = repo_root / "windows" / "ui" / "MainView.qml"
if not ui_source.is_file():
    raise SystemExit("PS Windows MainView.qml template is missing")
copyfile(ui_source, ROOT / "gui/src/qml/MainView.qml")

# Replace the upstream Chiaki settings screen with the original PS settings UI.
settings_source = repo_root / "templates" / "PSSettingsDialog.qml"
if not settings_source.is_file():
    raise SystemExit("PS settings dialog template is missing")
copyfile(settings_source, ROOT / "gui/src/qml/SettingsDialog.qml")

print("PS Windows patch applied: PS interface, LAN discovery, no pairing-PIN UI, automatic PSN registration, OpenGL/Fast defaults.")
