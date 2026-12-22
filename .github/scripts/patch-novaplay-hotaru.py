#!/usr/bin/env python3
"""Apply NovaPlay's UI/branding port to the native Hotaru webOS client.

Hotaru remains the native C/LVGL + libchiaki engine (AGPL-3.0). This patch
replaces the entry screen with the PS4 AutoConnect dashboard and retains the
native PSN, PIN pairing, discovery, settings and streaming paths.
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
    # layered blue panel and neon edge
    draw.rounded_rectangle((pad, pad, side-pad, side-pad), radius=int(side*.2),
                           fill=(5, 37, 105, 255), outline=(0, 143, 255, 255),
                           width=max(2, int(side*.018)))
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle((pad, pad, side-pad, side-pad), radius=int(side*.2),
                         outline=(0, 140, 255, 170), width=max(5, int(side*.04)))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2, int(side*.025))))
    im = Image.alpha_composite(im, glow)
    draw = ImageDraw.Draw(im)
    # N monogram
    font = None
    for candidate in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                      "/Library/Fonts/Arial Bold.ttf",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(candidate, int(side*.40))
            break
        except OSError:
            pass
    if font:
        bbox = draw.textbbox((0, 0), "N", font=font, stroke_width=0)
        x = (side - (bbox[2]-bbox[0])) // 2 - bbox[0]
        y = (side - (bbox[3]-bbox[1])) // 2 - bbox[1] - int(side*.02)
        draw.text((x, y), "N", font=font, fill=(255, 255, 255, 255))
    else:
        draw.line((side*.33, side*.68, side*.33, side*.32), fill="white", width=int(side*.07))
        draw.line((side*.33, side*.32, side*.67, side*.68), fill="white", width=int(side*.07))
        draw.line((side*.67, side*.68, side*.67, side*.32), fill="white", width=int(side*.07))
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

    shutil.copy2(repo / "hotaru-patches/src/net/novaplay_import_server.c",
                 hotaru / "src/net/novaplay_import_server.c")
    shutil.copy2(repo / "hotaru-patches/src/net/novaplay_import_server.h",
                 hotaru / "src/net/novaplay_import_server.h")

    # Add the phone-to-TV Chiaki JSON import to Hotaru's native config model.
    app_header = hotaru / "src/app.h"
    replace_once(app_header, "#include <stdbool.h>\n",
                 "#include <stdbool.h>\n#include <stddef.h>\n")
    replace_once(app_header, "bool app_local_ip(char *ifname, size_t ifname_len, char *ip, size_t ip_len);\n",
                 "bool app_local_ip(char *ifname, size_t ifname_len, char *ip, size_t ip_len);\n"
                 "int app_import_chiaki_settings(const char *path, char *message, size_t message_size);\n")

    app_source = hotaru / "src/app.c"
    replace_once(app_source, '#include "net/update.h"\n',
                 '#include "net/update.h"\n#include "net/novaplay_import_server.h"\n'
                 '#ifdef HOTARU_HAVE_LIBCHIAKI\n#include <json-c/json.h>\n#endif\n')
    replace_once(app_source, "    update_start();\n",
                 "    update_start();\n"
                 "    if (novaplay_import_server_start()) log_event(LOG_OK, \"IMPORT\", \"Local Chiaki import server ready\");\n"
                 "    else log_event(LOG_WARN, \"IMPORT\", \"Could not start local import server on port 8765\");\n")
    replace_once(app_source, "    save_pending();\n    disc_set(false);\n",
                 "    save_pending();\n    novaplay_import_server_stop();\n    disc_set(false);\n")
    replace_once(app_source, "void app_tick(void) {\n    log_pump();",
                 "void app_tick(void) {\n"
                 "    char import_path[256];\n"
                 "    if (novaplay_import_server_take(import_path, sizeof(import_path))) {\n"
                 "        char import_message[192];\n"
                 "        int imported = app_import_chiaki_settings(import_path, import_message, sizeof(import_message));\n"
                 "        remove(import_path);\n"
                 "        if (imported > 0) log_event(LOG_OK, \"IMPORT\", \"%s\", import_message);\n"
                 "        else log_event(LOG_ERR, \"IMPORT\", \"%s\", import_message[0] ? import_message : \"Import failed\");\n"
                 "    }\n"
                 "    log_pump();")

    import_impl = r'''
/* Import the host keys exported by Chiaki Android. PSN tokens are deliberately not inferred:
 * this file only carries local Remote Play registration keys, so signing into PSN remains explicit. */
static int import_base64_value(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static int import_base64_16(const char *src, uint8_t out[16]) {
    uint32_t acc = 0;
    int bits = 0, n = 0;
    if (!src || !src[0]) return 0;
    for (const unsigned char *p = (const unsigned char *)src; *p; p++) {
        if (*p == '=') break;
        int v = import_base64_value(*p);
        if (v < 0) {
            if (*p == '\r' || *p == '\n' || *p == ' ' || *p == '\t') continue;
            return 0;
        }
        acc = (acc << 6) | (uint32_t)v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            if (n >= 16) return 0;
            out[n++] = (uint8_t)(acc >> bits);
        }
    }
    return n;
}

static bool import_json_string(struct json_object *obj, const char *key, char *out, size_t cap) {
    struct json_object *v = NULL;
    if (!json_object_object_get_ex(obj, key, &v) || !v || json_object_get_type(v) != json_type_string) return false;
    const char *s = json_object_get_string(v);
    if (!s || !s[0]) return false;
    snprintf(out, cap, "%s", s);
    return true;
}

static bool import_mac(const char *s, uint8_t mac[6]) {
    unsigned int b[6];
    if (!s || sscanf(s, "%2x:%2x:%2x:%2x:%2x:%2x", &b[0], &b[1], &b[2], &b[3], &b[4], &b[5]) != 6)
        return false;
    for (int i = 0; i < 6; i++) {
        if (b[i] > 255) return false;
        mac[i] = (uint8_t)b[i];
    }
    return true;
}

int app_import_chiaki_settings(const char *path, char *message, size_t message_size) {
    if (message && message_size) message[0] = '\0';
#ifndef HOTARU_HAVE_LIBCHIAKI
    (void)path;
    if (message && message_size) snprintf(message, message_size, "This build has no native Chiaki backend");
    return 0;
#else
    if (!path || !path[0]) {
        if (message && message_size) snprintf(message, message_size, "No import file was supplied");
        return 0;
    }
    struct json_object *root = json_object_from_file(path);
    struct json_object *settings = NULL, *hosts = NULL;
    if (!root || !json_object_object_get_ex(root, "settings", &settings) || !settings ||
        json_object_get_type(settings) != json_type_object ||
        !json_object_object_get_ex(settings, "registered_hosts", &hosts) || !hosts ||
        json_object_get_type(hosts) != json_type_array) {
        if (root) json_object_put(root);
        if (message && message_size) snprintf(message, message_size, "Invalid Chiaki Settings JSON");
        return 0;
    }

    int imported = 0, updated = 0, last_entry = -1;
    size_t total = json_object_array_length(hosts);
    for (size_t i = 0; i < total; i++) {
        struct json_object *entry = json_object_array_get_idx(hosts, i);
        char target[32] = "", name[64] = "", mac_text[32] = "", reg64[128] = "", key64[128] = "";
        uint8_t reg_key[16], rp_key[16];
        if (!entry || json_object_get_type(entry) != json_type_object ||
            !import_json_string(entry, "target", target, sizeof(target)) ||
            !import_json_string(entry, "server_nickname", name, sizeof(name)) ||
            !import_json_string(entry, "server_mac", mac_text, sizeof(mac_text)) ||
            !import_json_string(entry, "rp_regist_key", reg64, sizeof(reg64)) ||
            !import_json_string(entry, "rp_key", key64, sizeof(key64)))
            continue;
        config_host_t host;
        memset(&host, 0, sizeof(host));
        snprintf(host.nickname, sizeof(host.nickname), "%s", name);
        host.is_ps5 = strstr(target, "PS5") != NULL;
        if (!import_mac(mac_text, host.server_mac) ||
            import_base64_16(reg64, reg_key) != 16 || import_base64_16(key64, rp_key) != 16)
            continue;
        memcpy(host.rp_regist_key, reg_key, sizeof(reg_key));
        memcpy(host.rp_key, rp_key, sizeof(rp_key));

        int existing = config_host_find(&host);
        bool ok = false;
        if (existing >= 0) {
            config_host_t merged = *config_host(existing);
            snprintf(merged.nickname, sizeof(merged.nickname), "%s", host.nickname);
            merged.is_ps5 = host.is_ps5;
            memcpy(merged.server_mac, host.server_mac, sizeof(host.server_mac));
            memcpy(merged.rp_regist_key, host.rp_regist_key, sizeof(host.rp_regist_key));
            memcpy(merged.rp_key, host.rp_key, sizeof(host.rp_key));
            ok = config_host_update(existing, &merged);
            if (ok) { last_entry = existing; updated++; }
        } else {
            ok = config_host_add(&host);
            if (ok) { last_entry = config_host_count() - 1; imported++; }
        }
    }
    json_object_put(root);
    if (imported + updated == 0) {
        if (message && message_size)
            snprintf(message, message_size, "No valid registered consoles were found in the JSON file");
        return 0;
    }

    config_save();
    hosts_sync();
    if (last_entry >= 0) {
        int selected = host_of_entry(last_entry);
        if (selected >= 0) g_selected = selected;
    }
    notify(APP_CHANGED_HOSTS);
    notify(APP_CHANGED_HOST);
    if (message && message_size)
        snprintf(message, message_size, "Imported %d console(s), updated %d existing console(s)",
                 imported, updated);
    return imported + updated;
#endif
}

'''
    replace_once(app_source, "/* first non-loopback IPv4 interface (the TV: wlan0) */",
                 import_impl + "/* first non-loopback IPv4 interface (the TV: wlan0) */")

    # Distinct application identity: never overwrite the earlier PulsePlay/NovaPlay app.
    appinfo_path = hotaru / "appinfo.json"
    appinfo = json.loads(appinfo_path.read_text(encoding="utf-8"))
    appinfo.update({
        "id": "com.novaplay.tv",
        "title": "NovaPlay",
        "appDescription": "Remote Play para PS4 e PS5 na LG webOS",
        "version": "3.0.0",
        "vendor": "NovaPlay",
        "iconColor": "#075CE5",
        "requiredPermissions": ["network.http", "network.https"],
    })
    appinfo_path.write_text(json.dumps(appinfo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    make_icon(hotaru / "assets/icon.png", 512)
    make_icon(hotaru / "assets/largeIcon.png", 1024)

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
        '"Scan the code with your phone\\'s camera"': '"Leia o QR Code com a câmera do celular"',
        '"Sign in to PlayStation Network"': '"Entre na PlayStation Network"',
        '"Scan with your phone\\'s camera"': '"Escaneie com a câmera do celular"',
        '"ADD A CONSOLE"': '"ADICIONAR CONSOLE"',
        '"Found %s on this network, so its address is filled in. Another console? "':
            '"Encontramos %s nesta rede e preenchemos o endereço. Outro console? "',
        '"The pad types it, so do the remote\\'s number keys"':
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
                 "        if (synthetic_ps4) {\n"
                 "            bool local_ps4 = false;\n"
                 "            for (int j = 0; j < g_disc.n; j++) if (!g_disc.list[j].ps5) local_ps4 = true;\n"
                 "            if (local_ps4) continue; /* local PS4 already has its own discovery/pairing flow */\n"
                 "        }\n"
                 "        char ps4_name[64] = \"PS4 principal\";\n"
                 "        if (synthetic_ps4) {\n"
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

    # Basic identity artwork is original NovaPlay artwork, not a renamed Hotaru logo.
    # Keep upstream LICENSE and source attribution files intact (AGPL-3.0).
    print("NovaPlay patch applied: native dashboard, Portuguese labels, independent app ID.")
    print("Native PSN registration, LAN discovery, pairing, stream and controller paths are retained.")


if __name__ == "__main__":
    main()
