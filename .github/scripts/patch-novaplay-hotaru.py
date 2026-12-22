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
    replace_once(home, "        case HOME_ROW:\\n            if (g.sec == HOME_SETTINGS) section_set(HOME_CONSOLES, true);\\n            else used = false; /* the top level: the remote's Back may exit */\\n            break;",\n                 "        case HOME_ROW:\\n            if (g.sec == HOME_SETTINGS) { section_set(HOME_CONSOLES, true); novaplay_home_show(true); }\\n            else used = false; /* the top level: the remote's Back may exit */\\n            break;")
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

    # Basic identity artwork is original NovaPlay artwork, not a renamed Hotaru logo.
    # Keep upstream LICENSE and source attribution files intact (AGPL-3.0).
    print("NovaPlay patch applied: native dashboard, Portuguese labels, independent app ID.")
    print("Native PSN registration, LAN discovery, pairing, stream and controller paths are retained.")


if __name__ == "__main__":
    main()
