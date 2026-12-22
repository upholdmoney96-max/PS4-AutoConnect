#!/usr/bin/env python3
"""Apply NovaPlay's UI/branding port to the native Hotaru webOS client.

NovaPlay Connect is packaged as its own native C/LVGL webOS executable.
It reuses the tested Chiaki Remote Play/session transport and webOS media
integration, but does not package or launch a separate Hotaru application.
The PSN-only account discovery and streaming paths are retained.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter


def replace_once(path: Path, old: str, new: str, *, required: bool = True) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        if required:
            raise SystemExit(f"PATCH FAILED: expected text not found in {path}: {old[:100]!r}")
        return
    if count > 1:
        raise SystemExit(f"PATCH FAILED: expected one match in {path}, found {count}: {old[:100]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def replace_many(path: Path, mapping: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in mapping.items():
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def make_icon(path: Path, side: int) -> None:
    im = Image.new("RGBA", (side, side), (2, 8, 22, 255))
    draw = ImageDraw.Draw(im)
    pad = int(side * 0.06)
    draw.rounded_rectangle((pad, pad, side-pad, side-pad), radius=int(side*.2),
                           fill=(5, 37, 105, 255), outline=(0, 143, 255, 255),
                           width=max(2, int(side*.018)))
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle((pad, pad, side-pad, side-pad), radius=int(side*.2),
                         outline=(0, 140, 255, 170), width=max(5, int(side*.04)))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2, int(side*.025))))
    im = Image.alpha_composite(im, glow)

    # Clean PlayStation-style PS monogram, drawn as filled vector silhouettes.
    import aggdraw
    scale = side / 512.0
    layer = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    ctx = aggdraw.Draw(layer)
    def path_from(commands):
        p = aggdraw.Path()
        for op, vals in commands:
            vals = [v * scale for v in vals]
            getattr(p, op)(*vals)
        return p
    white = (255, 255, 255, 255)
    # Upright P: solid stem and rounded upper bowl with a blue counter.
    p_outer = path_from([
        ("moveto", [174, 112]), ("lineto", [245, 112]),
        ("curveto", [332, 112, 365, 145, 365, 202]),
        ("curveto", [365, 260, 322, 289, 245, 289]),
        ("lineto", [222, 289]), ("lineto", [222, 385]),
        ("lineto", [174, 385]), ("close", [])
    ])
    ctx.path(p_outer, aggdraw.Brush(white))
    p_inner = path_from([
        ("moveto", [222, 158]), ("lineto", [247, 158]),
        ("curveto", [292, 158, 315, 169, 315, 202]),
        ("curveto", [315, 233, 292, 243, 247, 243]),
        ("lineto", [222, 243]), ("close", [])
    ])
    ctx.path(p_inner, aggdraw.Brush((5, 37, 105, 255)))
    ctx.flush()
    # Sweeping S ribbon beneath the P.
    ribbon = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ribbon)
    pts = [(322, 270), (286, 255), (247, 258), (207, 274),
           (171, 299), (151, 324), (157, 347), (181, 361),
           (220, 358), (263, 342), (306, 324), (343, 314),
           (365, 321), (369, 339), (352, 355), (324, 366)]
    pts = [(int(x*scale), int(y*scale)) for x,y in pts]
    rd.line(pts, fill=white, width=max(5, int(side*.068)), joint="curve")
    # Smooth the ribbon joins at icon resolution.
    ribbon = ribbon.filter(ImageFilter.GaussianBlur(max(0.4, side*.0015)))
    im = Image.alpha_composite(im, layer)
    im = Image.alpha_composite(im, ribbon)
    im.save(path)

def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch-novaplay-hotaru.py <repo-root> <hotaru-checkout>")
    repo = Path(sys.argv[1]).resolve()
    hotaru = Path(sys.argv[2]).resolve()
    if not (hotaru / "src/ui/home.c").is_file() or not (hotaru / "appinfo.json").is_file():
        raise SystemExit("The Hotaru checkout is incomplete.")

    # Copy the native dashboard into the Hotaru CMake source tree.
    patch_ui = repo / "hotaru-patches/src/ui"
    shutil.copy2(patch_ui / "novaplay_home.c", hotaru / "src/ui/novaplay_home.c")
    shutil.copy2(patch_ui / "novaplay_home.h", hotaru / "src/ui/novaplay_home.h")

    # Distinct application identity: install NovaPlay Connect beside the earlier NovaPlay app.
    appinfo_path = hotaru / "appinfo.json"
    appinfo = json.loads(appinfo_path.read_text(encoding="utf-8"))
    appinfo.update({
        "id": "com.novaplay.ps4",
        "main": "novaplay-ps4",
        "title": "PS4",
        "appDescription": "PS4 - Remote Play pela conta PlayStation Network",
        "version": "1.0.6",
        "vendor": "NovaPlay Connect",
        "iconColor": "#075CE5",
        "requiredPermissions": ["network.http", "network.https"],
    })
    appinfo_path.write_text(json.dumps(appinfo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    make_icon(hotaru / "assets/icon.png", 192)
    make_icon(hotaru / "assets/largeIcon.png", 512)

    # Integrate the new dashboard with the existing native Home state machine.
    home = hotaru / "src/ui/home.c"
    replace_once(home, '#include "home_internal.h"\n', '#include "home_internal.h"\n#include "novaplay_home.h"\n')
    replace_once(home, "void home_key(uint32_t k) {\n    if (app_conn_state() == CONN_CONNECTING)",
                 "void home_key(uint32_t k) {\n    if (novaplay_home_active()) { novaplay_home_key(k); return; }\n    if (app_conn_state() == CONN_CONNECTING)")
    replace_once(home, "bool home_back(void) {\n    if (app_conn_state() == CONN_CONNECTING)",
                 "bool home_back(void) {\n    if (novaplay_home_active()) return novaplay_home_back();\n    if (app_conn_state() == CONN_CONNECTING)")
    replace_once(home, "        case HOME_ROW:\n            if (g.sec == HOME_SETTINGS) section_set(HOME_CONSOLES, true);\n            else used = false; /* the top level: the remote's Back may exit */\n            break;",
                 "        case HOME_ROW:\n            if (g.sec == HOME_SETTINGS) { section_set(HOME_CONSOLES, true); novaplay_home_show(true); }\n            else used = false; /* the top level: the remote's Back may exit */\n            break;")
    replace_once(home, "void home_section_step(int dir) {\n    int s = g.sec + (dir > 0 ? 1 : -1);",
                 "void home_section_step(int dir) {\n    if (novaplay_home_active()) { novaplay_home_key(dir > 0 ? LV_KEY_DOWN : LV_KEY_UP); return; }\n    int s = g.sec + (dir > 0 ? 1 : -1);")
    replace_once(home, "        case APP_CHANGED_PIN: break;\n    }\n}\n\nvoid home_values_changed(void)",
                 "        case APP_CHANGED_PIN: break;\n    }\n    novaplay_home_refresh();\n}\n\nvoid home_values_changed(void)")
    replace_once(home, "    hero_set(true);\n}\n\n/* ---------- tests ---------- */",
                 "    hero_set(true);\n    novaplay_home_create(g.root); /* NovaPlay owns the visible dashboard; Hotaru remains the backend. */\n}\n\n/* ---------- tests ---------- */")
    # The implementation belongs in home.c because it must use Home's private settings state.
    helper = r'''
/* Open a native settings panel from NovaPlay's dashboard. */
void home_open_settings_panel(int panel) {
    if (panel < 0 || panel >= SET__N) return;
    novaplay_home_show(false);
    g.focus[HOME_SETTINGS] = panel;
    section_set(HOME_SETTINGS, true);
    g.zone = HOME_PANEL;
    g.item = home_settings_first_row(panel);
    if (g.item < 0) {
        g.zone = HOME_ROW;
        g.item = 0;
    } else {
        home_settings_focus(panel, g.item);
    }
    paint();
}

'''
    replace_once(home, "/* ---------- tests ---------- */", helper + "/* ---------- tests ---------- */")

    # The original Hotaru home is no longer the first screen; keep its settings panels usable.
    internal = hotaru / "src/ui/home_internal.h"
    replace_once(internal, '#define HOME_SOURCE_URL "github.com/renjfk/hotaru-webos"',
                 '#define HOME_SOURCE_URL "github.com/upholdmoney96-max/PS4-AutoConnect"')

    # Translate all user-visible core panels without changing the underlying control logic.
    replace_many(hotaru / "src/ui/home_settings.c", {
        'static const char *const g_names[SET__N] = { "Stream", "Controller", "PSN account", "Log", "About" };':
        'static const char *const g_names[SET__N] = { "Vídeo", "Controle", "Conta PSN", "Registros", "Sobre" };',
        '"Data saver"': '"Economia de dados"',
        '"Balanced"': '"Equilibrado"',
        '"High quality"': '"Alta qualidade"',
        '"Custom"': '"Personalizado"',
        '"Preset"': '"Predefinição"',
        '"Quality"': '"Qualidade"',
        '"Codec"': '"Codec"',
        '"Bitrate"': '"Taxa de bits"',
        '"Smooth playback"': '"Suavização"',
        '"Picture and bandwidth in one choice"': '"Imagem e consumo de rede em uma escolha"',
        '"Resolution and frame rate together"': '"Resolução e taxa de quadros"',
        '"Lower it if the picture stutters"': '"Reduza se a imagem travar"',
        '"Hides Wi-Fi stalls, adds this much delay"': '"Reduz travamentos do Wi-Fi e adiciona atraso"',
        '"Add a PSN account"': '"Adicionar conta PSN"',
        '"Sign in on your phone; it sits next to the others"': '"Entre pelo celular; ela ficará junto das demais"',
        '"Not signed in"': '"Não conectado"',
        '"Signed in on this TV"': '"Conectado nesta TV"',
        '"Account ID only: not signed in"': '"Somente ID da conta; sem login"',
        '"Sign in to find your consoles"': '"Entre para localizar seus consoles"',
        '"console%s"': '"console%s"',
        '"and %d more"': '"e mais %d"',
        '"CONSOLES ON THIS ACCOUNT"': '"CONSOLES NESTA CONTA"',
        '"PLAYSTATION NETWORK"': '"PLAYSTATION NETWORK"',
        '"Remote Play"': '"Uso remoto"',
        '"Network"': '"Rede"',
        '"Built with"': '"Tecnologia"',
        '"Diagnostics"': '"Diagnóstico"',
        '"/tmp/hotaru.log"': '"/tmp/novaplay.log"',
        '"Hotaru " HOTARU_VERSION': '"NovaPlay " HOTARU_VERSION',
        '"Hotaru"': '"NovaPlay"',
        '"Open source (AGPL-3.0), built on chiaki-ng. "': '"Cliente NovaPlay baseado em Hotaru e chiaki-ng (AGPL-3.0). "',
    })
    replace_many(hotaru / "src/ui/register.c", {
        '"Sign in"': '"Entrar"',
        '"How"': '"Como conectar"',
        '"Console"': '"Console"',
        '"Account"': '"Conta"',
        '"Address"': '"Endereço"',
        '"Pairing"': '"Pareamento"',
        '"Ready"': '"Pronto"',
        '"SETTINGS  >  SYSTEM  >  REMOTE PLAY"': '"CONFIGURAÇÕES  >  SISTEMA  >  USO REMOTO"',
        '"Link Device"': '"Vincular dispositivo"',
        '"Add a console"': '"Adicionar console"',
        '"Pick how this TV reaches it. Add it both ways and it stays one console, with the local network "':
            '"Escolha como conectar esta TV ao console. É possível manter a conexão local e pela PSN no mesmo dispositivo. "',
        '"Which console is it?"': '"Qual é o console?"',
        '"Pick the one you are pairing."': '"Selecione o modelo que deseja parear."',
        '"Your PSN account"': '"Sua conta PSN"',
        '"PAIR AS"': '"PAREAR COM"',
        '"Where is it on your network?"': '"Onde está o console na sua rede?"',
        '"Enter the PIN it shows"': '"Informe o PIN exibido no console"',
        '"On the console: Settings > System > Remote Play > Link Device. The PIN stays valid for 5 minutes."':
            '"No console: Configurações > Sistema > Uso remoto > Vincular dispositivo. O PIN expira em 5 minutos."',
        '"Keep the Link Device screen open on the console. This takes a few seconds."':
            '"Mantenha a tela de vinculação aberta no console. O processo leva alguns segundos."',
        '"Signing in"': '"Entrando na PSN"',
        '"Sign in with your phone"': '"Entrar usando o celular"',
        "\"Scan the code with your phone's camera\"": '"Leia o QR Code com a câmera do celular"',
        '"Sign in to PlayStation Network"': '"Entre na PlayStation Network"',
        "\"Scan with your phone's camera\"": '"Escaneie com a câmera do celular"',
        '"ADD A CONSOLE"': '"ADICIONAR CONSOLE"',
        '"Found %s on this network, so its address is filled in. Another console? "':
            '"Encontramos %s nesta rede e preenchemos o endereço. Outro console? "',
        "\"The pad types it, so do the remote's number keys\"":
            '"Use o controle para digitar ou as teclas numéricas do controle remoto."',
    })
    replace_many(hotaru / "src/ui/stream_menu.c", {
        '"Resume"': '"Continuar"',
        '"Stream quality"': '"Qualidade de vídeo"',
        '"Smooth playback"': '"Suavização"',
        '"Controller"': '"Controle"',
        '"End and sleep"': '"Encerrar e colocar em repouso"',
        '"End the session"': '"Encerrar sessão"',
        '"Rumble %s"': '"Vibração %s"',
        '"on"': '"ligada"',
        '"off"': '"desligada"',
    })
    # Rebrand persistent configuration so this is a separate app installation.
    replace_many(hotaru / "src/config/config.c", {
        '"hotaru.conf"': '"novaplay.conf"',
        '"/tmp/hotaru"': '"/tmp/novaplay"',
        '"%s/.hotaru"': '"%s/.novaplay"',
    })
    replace_many(hotaru / "src/config/config.h", {
        "$HOTARU_CONFIG_DIR/hotaru.conf": "$NOVAPLAY_CONFIG_DIR/novaplay.conf",
        "$HOME/conf/hotaru.conf": "$HOME/conf/novaplay.conf",
        "$HOME/.hotaru": "$HOME/.novaplay",
        "/tmp/hotaru": "/tmp/novaplay",
        "HOTARU_CONFIG_DIR": "NOVAPLAY_CONFIG_DIR",
        "HOTARU_CONFIG_H": "NOVAPLAY_CONFIG_H",
    })
    replace_many(hotaru / "src/net/update.h", {
        '#define UPDATE_REPO "renjfk/hotaru-webos"':
        '#define UPDATE_REPO "upholdmoney96-max/PS4-AutoConnect"',
    })



    # Remove the upstream product's visible labels and runtime environment names.
    replace_many(hotaru / "src/chiaki/session.h", {
        '"Hotaru needs webOS 4 or newer"': '"NovaPlay Connect requires webOS 4 or newer"',
    })
    replace_many(hotaru / "src/config/config.c", {
        '"HOTARU_CONFIG_DIR"': '"NOVAPLAY_CONNECT_CONFIG_DIR"',
        '# Hotaru settings, written by the app (format: see src/config/config.h)': '# NovaPlay Connect settings',
    })
    replace_many(hotaru / "src/input/gamepad.c", {
        '"HOTARU_INPUT_DIR"': '"NOVAPLAY_CONNECT_INPUT_DIR"',
        '"HOTARU_SYS_INPUT_DIR"': '"NOVAPLAY_CONNECT_SYS_INPUT_DIR"',
        '"Hotaru reads %s"': '"NovaPlay Connect reads %s"',
    })
    replace_many(hotaru / "src/net/update.c", {
        '"hotaru/"': '"novaplay-connect/"',
        '"HOTARU_UPDATE_LATEST"': '"NOVAPLAY_CONNECT_UPDATE_LATEST"',
        '"Hotaru %s is out (this is %s)"': '"NovaPlay Connect %s is out (this is %s)"',
    })
    replace_many(hotaru / "src/ui/home_settings.c", {
        '"Hotaru " HOTARU_VERSION': '"NovaPlay Connect " HOTARU_VERSION',
        '"Logs input, discovery and frame timing to /tmp/hotaru.log"':
            '"Logs input, discovery and frame timing to /tmp/novaplay-connect.log"',
        '"Hotaru"': '"NovaPlay Connect"',
    })
    replace_many(hotaru / "src/ui/splash.c", {
        '"HOTARU_SPLASH_MS"': '"NOVAPLAY_CONNECT_SPLASH_MS"',
        '"Hotaru"': '"NovaPlay Connect"',
    })
    main_source = hotaru / "src/main.c"
    replace_once(main_source, 'if (!getenv("HOTARU_NO_SPLASH")) splash_show();',
                 '/* NovaPlay Connect opens directly in its own native dashboard. */')


    # Scrub remaining product-name strings from native app source. Keep the upstream
    # license and third-party notices untouched; they must retain source attribution.
    for source in (hotaru / "src").rglob("*"):
        if not source.is_file() or source.suffix not in {".c", ".h"}:
            continue
        text = source.read_text(encoding="utf-8")
        cleaned = text
        for old, new in {
            "Hotaru": "NovaPlay Connect",
            "hotaru/": "novaplay-connect/",
            "com.renjfk.hotaru": "com.novaplay.connect",
            "/tmp/hotaru": "/tmp/novaplay-connect",
            "hotaru.conf": "novaplay-connect.conf",
            "HOTARU_CONFIG_DIR": "NOVAPLAY_CONNECT_CONFIG_DIR",
            "HOTARU_INPUT_DIR": "NOVAPLAY_CONNECT_INPUT_DIR",
            "HOTARU_SYS_INPUT_DIR": "NOVAPLAY_CONNECT_SYS_INPUT_DIR",
            "HOTARU_UPDATE_LATEST": "NOVAPLAY_CONNECT_UPDATE_LATEST",
            "HOTARU_PROBE": "NOVAPLAY_CONNECT_PROBE",
            "HOTARU_SPLASH_MS": "NOVAPLAY_CONNECT_SPLASH_MS",
            "HOTARU_ASSETS_DIR": "NOVAPLAY_CONNECT_ASSETS_DIR",
        }.items():
            cleaned = cleaned.replace(old, new)
        if cleaned != text:
            source.write_text(cleaned, encoding="utf-8")

    cmake = hotaru / "CMakeLists.txt"
    replace_many(cmake, {
        "project(hotaru VERSION": "project(novaplay-ps4 VERSION",
        "add_executable(hotaru ${HOTARU_SOURCES})": "add_executable(novaplay-ps4 ${HOTARU_SOURCES})",
        "target_compile_options(hotaru PRIVATE": "target_compile_options(novaplay-ps4 PRIVATE",
        "target_compile_definitions(hotaru PRIVATE": "target_compile_definitions(novaplay-ps4 PRIVATE",
        "target_include_directories(hotaru SYSTEM PRIVATE": "target_include_directories(novaplay-ps4 SYSTEM PRIVATE",
        "target_link_libraries(hotaru PRIVATE": "target_link_libraries(novaplay-ps4 PRIVATE",
        "install(TARGETS hotaru RUNTIME": "install(TARGETS novaplay-ps4 RUNTIME",
        "add_custom_target(hotaru-package": "add_custom_target(novaplay-ps4-package",
        "install(DIRECTORY assets/devices DESTINATION assets)": (
            "install(FILES assets/devices/ps5.png assets/devices/ps4.png "
            "assets/devices/ds4.png assets/devices/unknown.png DESTINATION assets/devices)"
        ),
    })
    replace_once(cmake, "target_compile_options(novaplay-ps4 PRIVATE -Wall -Wextra)",
                 "target_compile_options(novaplay-ps4 PRIVATE -Wall -Wextra -O2 -ffunction-sections -fdata-sections)\n"
                 "target_link_options(novaplay-ps4 PRIVATE -Wl,--gc-sections)")

    build_script = hotaru / "build.sh"
    replace_many(build_script, {
        'cmake --build "$BUILD" --target hotaru -j': 'cmake --build "$BUILD" --target novaplay-ps4 -j',
        'cmake --build "$BUILD" --target hotaru-package': 'cmake --build "$BUILD" --target novaplay-ps4-package',
        '-DCMAKE_BUILD_TYPE=Release': '-DCMAKE_BUILD_TYPE=MinSizeRel',
    })
    replace_once(build_script, 'cmake --build "$BUILD" --target novaplay-ps4 -j"$(nproc 2>/dev/null || sysctl -n hw.ncpu)"\n',
                 'cmake --build "$BUILD" --target novaplay-ps4 -j"$(nproc 2>/dev/null || sysctl -n hw.ncpu)"\n'
                 '"$TOOLCHAIN_DIR/bin/arm-webos-linux-gnueabi-strip" --strip-unneeded "$BUILD/novaplay-ps4"\n')

    # The app's startup, diagnostics and persistent data belong to NovaPlay Connect.
    main_source = hotaru / "src/main.c"
    replace_many(main_source, {
        '"HOTARU_PROBE"': '"NOVAPLAY_CONNECT_PROBE"',
        '"/tmp/hotaru-probe"': '"/tmp/novaplay-connect-probe"',
        '"Hotaru %s starting': '"NovaPlay Connect %s starting',
    })
    replace_once(hotaru / "src/log.h", '#define LOG_PATH "/tmp/hotaru.log"',
                 '#define LOG_PATH "/tmp/novaplay-connect.log"', required=False)
    art_source = hotaru / "src/ui/art.c"
    replace_many(art_source, {
        '"HOTARU_ASSETS_DIR"': '"NOVAPLAY_CONNECT_ASSETS_DIR"',
    })

    # Fail early if CMake or the launcher would still ship/launch the old binary.
    cmake_text = cmake.read_text(encoding="utf-8")
    if "add_executable(novaplay-ps4 " not in cmake_text or "install(TARGETS novaplay-ps4 " not in cmake_text:
        raise SystemExit("PATCH FAILED: NovaPlay Connect native target was not installed")
    if "add_executable(hotaru " in cmake_text or "install(TARGETS hotaru " in cmake_text:
        raise SystemExit("PATCH FAILED: Hotaru executable target remains")
    if appinfo.get("main") != "novaplay-ps4":
        raise SystemExit("PATCH FAILED: webOS appinfo does not launch novaplay-ps4")

    # Port the Android APK's PS4 primary-console PSN fallback into the native C backend.
    # The PS4 list endpoint may be empty even when the signed-in account has a primary PS4.
    session = hotaru / "src/chiaki/session_real.c"
    replace_once(session, "    bool failed = false;\n",
                 "    bool failed = false;\n    bool any_list_succeeded = false;\n")
    replace_once(session, "        for (size_t i = 0; i < count && n < SESSION_PSN_DEVICES_MAX; i++) {",
                 "        any_list_succeeded = true;\n"
                 "        for (size_t i = 0; i < count && n < SESSION_PSN_DEVICES_MAX; i++) {")
    replace_once(session, "    free(job);\n    ev.device_count = n;",
                 "    bool have_ps4 = false;\n"
                 "    for (int i = 0; i < n; i++) if (!ev.devices[i].ps5) have_ps4 = true;\n"
                 "    if (any_list_succeeded && !have_ps4 && n < SESSION_PSN_DEVICES_MAX) {\n"
                 "        snprintf(ev.devices[n].name, sizeof(ev.devices[n].name), \"PS4 principal\");\n"
                 "        memset(ev.devices[n].uid, 0, sizeof(ev.devices[n].uid));\n"
                 "        ev.devices[n].ps5 = false;\n"
                 "        n++;\n"
                 "        log_msg(\"psn: using the Android-compatible PS4 primary-console route\");\n"
                 "    }\n"
                 "    free(job);\n    ev.device_count = n;")

    app_source = hotaru / "src/app.c"
    replace_once(app_source,
                 "static bool has_lan(const config_host_t *c) { return c->addr[0] != '\\0'; }\n"
                 "static bool has_psn(const config_host_t *c) { return c->via_psn && (uid_set(c->psn_uid) || !c->addr[0]); }\n",
                 "static bool host_mac_set(const uint8_t mac[6]) { return mac[0] || mac[1] || mac[2] || mac[3] || mac[4] || mac[5]; }\n"
                 "static bool has_lan(const config_host_t *c) { return strcmp(c->addr, \"psn:primary-ps4\") != 0 && (c->addr[0] != '\\0' || host_mac_set(c->server_mac)); }\n"
                 "static bool has_psn(const config_host_t *c) { return c->via_psn && (uid_set(c->psn_uid) || !has_lan(c)); }\n")
    # Imported Chiaki hosts are identified by MAC before they have a cached IP.
    # Let LAN discovery match that MAC and persist the currently assigned address.
    replace_once(app_source,
                 "        int m = c->addr[0] ? found_index(c, &by_mac) : -1;",
                 "        int m = found_index(c, &by_mac);")
    replace_once(app_source,
                 "        if (m < 0 || !by_mac || !strcmp(c->addr, g_disc.list[m].addr)) continue;",
                 "        if (m < 0 || !by_mac || !strcmp(c->addr, g_disc.list[m].addr)) continue;")

    replace_once(app_source,
                 "        const session_psn_device_t *d = &ev->devices[i];\n        config_host_t h;",
                 "        const session_psn_device_t *d = &ev->devices[i];\n"
                 "        bool synthetic_ps4 = !d->ps5 && !memcmp(d->uid, (uint8_t[32]){0}, 32) &&\n"
                 "                             !strcmp(d->name, \"PS4 principal\");\n"
                 "        int local_ps4 = -1, local_ps4_count = 0;\n"
                 "        if (synthetic_ps4) {\n"
                 "            for (int j = 0; j < g_disc.n; j++) {\n"
                 "                if (!g_disc.list[j].ps5) { local_ps4 = j; local_ps4_count++; }\n"
                 "            }\n"
                 "        }\n"
                 "        char ps4_name[64] = \"PS4 principal\";\n"
                 "        if (synthetic_ps4 && local_ps4_count == 1 && g_disc.list[local_ps4].name[0]) {\n"
                 "            snprintf(ps4_name, sizeof(ps4_name), \"%s\", g_disc.list[local_ps4].name);\n"
                 "        } else if (synthetic_ps4) {\n"
                 "            for (int j = 0; j < config_host_count(); j++) {\n"
                 "                const config_host_t *existing = config_host(j);\n"
                 "                if (existing && !existing->is_ps5 && !existing->via_psn && existing->nickname[0]) {\n"
                 "                    snprintf(ps4_name, sizeof(ps4_name), \"%s\", existing->nickname);\n"
                 "                    break;\n"
                 "                }\n"
                 "            }\n"
                 "        }\n"
                 "        config_host_t h;")
    replace_once(app_source,
                 "        snprintf(h.nickname, sizeof(h.nickname), \"%s\", d->name);\n"
                 "        h.is_ps5 = d->ps5;",
                 "        snprintf(h.nickname, sizeof(h.nickname), \"%s\", synthetic_ps4 ? ps4_name : d->name);\n"
                 "        if (synthetic_ps4) snprintf(h.addr, sizeof(h.addr), \"psn:primary-ps4\");\n"
                 "        h.is_ps5 = d->ps5;")

    # Never prefer old local PIN records in NovaPlay. Only PSN-discovered consoles are shown/used.
    replace_once(app_source,
                 "        h->route = !lan || (psn && psn->prefer_psn) ? ROUTE_PSN : ROUTE_LAN; /* the PIN pairing first */",
                 "        if (!psn) { g_host_count--; continue; } /* no PSN route: do not expose a local PIN-only host */\n"
                 "        g_routes[k].lan = -1; /* discard any old local route: PSN is the only transport */\n"
                 "        h->addr = \"via PSN\";\n"
                 "        h->firmware = \"\";\n"
                 "        h->running = \"\";\n"
                 "        h->state = HOST_UNKNOWN;\n"
                 "        h->lan = false;\n"
                 "        h->psn = true;\n"
                 "        h->route = ROUTE_PSN; /* account-based Remote Play only */")

    # Basic identity artwork is original NovaPlay artwork, not a renamed Hotaru logo.
    # Keep upstream LICENSE and source attribution files intact (AGPL-3.0).

    # NovaPlay gameplay profile: keep a Full HD / 60 fps target while preserving
    # the configured bitrate and the TV's hardware NDL decoder.
    session = hotaru / "src/chiaki/session_real.c"
    replace_once(session,
        """    ChiakiVideoResolutionPreset res =
        stream->width <= 1280 ? CHIAKI_VIDEO_RESOLUTION_PRESET_720p : CHIAKI_VIDEO_RESOLUTION_PRESET_1080p;
    chiaki_connect_video_profile_preset(&info->video_profile, res,
                                        stream->fps >= 60 ? CHIAKI_VIDEO_FPS_PRESET_60 : CHIAKI_VIDEO_FPS_PRESET_30);
    info->video_profile.bitrate = (unsigned int)stream->bitrate_kbps;""",
        """    /* NovaPlay targets Full HD at 60 fps; bitrate remains user-configurable. */
    chiaki_connect_video_profile_preset(&info->video_profile, CHIAKI_VIDEO_RESOLUTION_PRESET_1080p,
                                        CHIAKI_VIDEO_FPS_PRESET_60);
    info->video_profile.bitrate = (unsigned int)stream->bitrate_kbps;""")
    replace_once(session,
        "    g_frame_ms = 1000.0 / (stream->fps > 0 ? stream->fps : 60);",
        "    g_frame_ms = 1000.0 / 60.0;")
    replace_once(session,
        """static void video_feed_cb(int tag, uint8_t *data, size_t len, uint32_t pushed_ms, void *user) {
    (void)tag;
    (void)user;
    int smooth = config_get()->stream.smooth_ms;""",
        """static void video_feed_cb(int tag, uint8_t *data, size_t len, uint32_t pushed_ms, void *user) {
    (void)tag;
    (void)user;
    int smooth = 0; /* no artificial playout delay: prioritize game response */""")
    config = hotaru / "src/config/config.c"
    replace_once(config,
        """    if (s->fps != 30 && s->fps != 60) s->fps = g_defaults.stream.fps;""",
        """    s->width = 1920;
    s->height = 1080;
    s->fps = 60;
    s->smooth_ms = 0;""")
    settings = hotaru / "src/ui/home_settings.c"
    replace_once(settings,
        """static const stream_preset_t g_presets[] = {
    { "Economia de dados", 1280, 720, 60, 8000 },
    { "Equilibrado", 1920, 1080, 60, 15000 },
    { "Alta qualidade", 1920, 1080, 60, 30000 },
};""",
        """static const stream_preset_t g_presets[] = {
    { "Economia de dados", 1920, 1080, 60, 10000 },
    { "Equilibrado", 1920, 1080, 60, 15000 },
    { "Alta qualidade", 1920, 1080, 60, 20000 },
};""")
    replace_once(settings,
        """static const char *const g_quality_opts[] = { "720p30", "720p60", "1080p30", "1080p60" };""",
        """static const char *const g_quality_opts[] = { "1080p60" };""")
    replace_once(settings,
        "static int quality_index(const stream_settings_t *s) { return (s->height >= 1080) * 2 + (s->fps >= 60); }",
        "static int quality_index(const stream_settings_t *s) { (void)s; return 0; }")
    replace_once(settings,
        """    *w = i >= 2 ? 1920 : 1280;
    *h = i >= 2 ? 1080 : 720;
    *fps = i % 2 ? 60 : 30;""",
        """    (void)i;
    *w = 1920;
    *h = 1080;
    *fps = 60;""")
    replace_once(settings,
        "static const int g_smooth_ms[] = { 0, 100, 150, 200 };",
        "static const int g_smooth_ms[] = { 0, 0, 0, 0 };")
    replace_once(settings,
        """static const char *const g_smooth_opts[] = { "Off", "100 ms", "150 ms", "200 ms" };""",
        """static const char *const g_smooth_opts[] = { "Off", "Off", "Off", "Off" };""")

    print("NovaPlay Connect: native executable, own launcher, PSN-only flow and optimized 1080p60 target.")
    print("Only novaplay-ps4 is installed; the Hotaru launcher is not included in the IPK.")


if __name__ == "__main__":
    main()
