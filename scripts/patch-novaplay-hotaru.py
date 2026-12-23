#!/usr/bin/env python3
"""Patch the pinned Hotaru native webOS client into Play, keeping its native streaming core.

This intentionally changes the app's own presentation and Portuguese user-facing copy.
It does not copy Hotaru's package identity or remove its AGPL/third-party notices.
"""
from __future__ import annotations

import json
import os
import re
import struct
import sys
import zlib
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError as exc:
    raise SystemExit("Pillow is required to generate Play's launcher icon") from exc


HOTARU_SHA = "9f80f93820af958cc08d7721824fba0bfa38490f"
APP_ID = "com.play.tv"
APP_TITLE = "Play"
APP_VERSION = "3.0.7"


def replace_literals(root: Path, relative: str, mapping: dict[str, str]) -> None:
    path = root / relative
    text = path.read_text(encoding="utf-8")
    original = text
    for before, after in mapping.items():
        text = text.replace('"' + before + '"', '"' + after + '"')
    if text == original:
        raise RuntimeError(f"No Play text patch applied to {relative}; upstream changed?")
    path.write_text(text, encoding="utf-8")


def write_icon(root: Path) -> None:
    """Render Play's native launcher mark: a luminous blue N with an orbit motif."""
    from PIL import ImageFilter

    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    size = 512

    # Deep navy radial background, kept legible against the webOS dark launcher.
    im = Image.new("RGB", (size, size), (2, 6, 24))
    px = im.load()
    for y in range(size):
        for x in range(size):
            dx, dy = (x - 250) / 380.0, (y - 230) / 380.0
            glow = max(0.0, 1.0 - (dx * dx + dy * dy) ** 0.5)
            px[x, y] = (
                int(2 + 4 * glow),
                int(6 + 24 * glow),
                int(24 + 106 * glow),
            )

    # Neon orbit and border are blurred first, then composited under the mark.
    halo = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for width, color in [(18, (0, 82, 255, 150)), (8, (0, 185, 255, 220)), (3, (115, 239, 255, 240))]:
        hd.arc((38, 82, 474, 442), start=198, end=338, fill=color, width=width)
        hd.arc((48, 58, 468, 452), start=18, end=158, fill=color, width=max(2, width - 2))
    hd.rounded_rectangle((19, 19, 493, 493), radius=112,
                         outline=(0, 120, 255, 220), width=8)
    halo_blur = halo.filter(ImageFilter.GaussianBlur(18))
    im = Image.alpha_composite(im.convert("RGBA"), halo_blur)
    im = Image.alpha_composite(im, halo)

    # The N is one solid, angular ribbon, not a font glyph.
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    n_poly = [
        (118, 118), (202, 118), (374, 318), (374, 118),
        (430, 118), (430, 394), (345, 394), (174, 194),
        (174, 394), (118, 394),
    ]
    md.polygon(n_poly, fill=255)

    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(16))
    shadow_color = Image.new("RGBA", (size, size), (0, 35, 150, 210))
    shadow.alpha_composite(Image.composite(shadow_color, Image.new("RGBA", (size, size)), shadow_mask))
    im = Image.alpha_composite(im, shadow)

    gradient = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gp = gradient.load()
    for y in range(118, 395):
        t = (y - 118) / 276.0
        # Icy cyan at the top, saturated electric blue at the bottom.
        c = (int(36 * (1 - t)), int(226 - 118 * t), 255, 255)
        for x in range(118, 431):
            gp[x, y] = c
    ribbon = Image.composite(gradient, Image.new("RGBA", (size, size)), mask)
    im = Image.alpha_composite(im, ribbon)

    # Crisp cyan rim plus a restrained highlight along the upper diagonal.
    rim = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim)
    rd.line([(118, 118), (202, 118), (374, 318), (374, 118), (430, 118)],
            fill=(150, 247, 255, 235), width=5, joint="curve")
    rd.line([(118, 118), (118, 394), (174, 394), (174, 194), (345, 394), (430, 394)],
            fill=(0, 155, 255, 230), width=5, joint="curve")
    im = Image.alpha_composite(im, rim)

    # Fine glass-like inner highlight on the N's upper edge.
    shine = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shine)
    sd.line([(135, 132), (195, 132), (368, 330)],
            fill=(255, 255, 255, 100), width=3, joint="curve")
    im = Image.alpha_composite(im, shine)

    final = im.convert("RGB")
    final.save(assets / "icon.png", optimize=True)
    final.resize((512, 512), Image.Resampling.LANCZOS).save(assets / "largeIcon.png", optimize=True)



def replace_source_once(root: Path, relative: str, before: str, after: str) -> None:
    path = root / relative
    source = path.read_text(encoding="utf-8")
    if before not in source:
        raise RuntimeError(f"Source patch target not found in {relative}: {before[:100]!r}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-play-hotaru.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    required = [root / "appinfo.json", root / "CMakeLists.txt", root / "src/app.c",
                root / "src/chiaki/session_real.c", root / "src/ui/home.c",
                root / "src/ui/register.c", root / "LICENSE", root / "THIRD_PARTY_NOTICES.md"]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        raise SystemExit("Not a complete Hotaru checkout: " + ", ".join(missing))

    info_path = root / "appinfo.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info.update({
        "id": APP_ID,
        "type": "native",
        "main": "hotaru",
        "icon": "icon.png",
        "largeIcon": "largeIcon.png",
        "title": APP_TITLE,
        "appDescription": "Play - Remote Play nativo para PS4 e PS5 em TVs LG webOS",
        "version": APP_VERSION,
        "vendor": "Play",
        "iconColor": "#006BFF",
    })
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    home = {
        "Hotaru %s is available": "Play %s está disponível",
        "Ready, playing %s": "Pronto: executando %s",
        "Ready on this network": "Pronto nesta rede",
        "In rest mode: Start Remote Play wakes it up": "Em repouso: Conectar Agora ativa o console",
        "Not on this network: plays over PSN": "Fora da rede local: conecta pela PSN",
        "Not found on this network": "Não encontrado nesta rede",
        "Paired with a PIN, also on your PSN account": "Conectado à rede local e à sua conta PSN",
        "Paired with a PIN on this network": "Disponível na rede local",
        "On your PSN account: plays over the internet": "Na sua conta PSN: acesso pela internet",
        "VIA PSN": "PELA PSN",
        "NEW CONSOLE": "LOCALIZAR CONSOLE",
        "Add a console": "Localizar Console",
        "Pair a PS5 or PS4 with its PIN, or sign in to PSN": "Entre na sua conta PSN para localizar seu console",
        "Start Remote Play": "Conectar Agora",
        "Stream quality": "Qualidade da transmissão",
        "Smooth playback": "Suavização",
        "Controller": "Controle",
        "Settings": "Configurações",
        "Select": "Selecionar",
        "Back": "Voltar",
        "Cancel": "Cancelar",
        "Create": "Criar",
        "Capture": "Capturar",
        "Share": "Compartilhar",
        "Start": "Iniciar",
        "Plus": "Mais",
        "Options": "Opções",
        "The menu during the game": "Menu durante o jogo",
        "Waking up %s": "Ativando %s",
        "the console": "o console",
        "Connecting to %s%s": "Conectando a %s%s",
        " over PSN": " pela PSN",
        "It was in rest mode": "O console estava em repouso",
        "Starting Remote Play": "Iniciando Remote Play",
        "Reaching the console": "Localizando o console",
        "Local connection failed, trying over PSN": "Falha na rede local. Tentando pela PSN",
        "Not on this network, trying over PSN": "Fora da rede local. Tentando pela PSN",
        "PIN or PSN account": "Conta PSN",
        "Local network and PSN": "Rede local e PSN",
        "Local network": "Rede local",
        "PIN pairing": "Conexão local",
        "Over PSN": "Pela PSN",
        "Through your PSN account, from anywhere": "Pela sua conta PSN, de qualquer lugar",
        "Wake up": "Ativar console",
        "Turn it on from rest mode": "Ligar do modo de repouso",
        "Forget this console": "Remover console",
        "Removes its pairing from this TV": "Remove o vínculo desta TV",
        "   Wake-up sent": "   Comando de ativação enviado",
        "Forget %s?": "Remover %s?",
        "Its PIN pairing and its PSN entry leave this TV. Add it again to play it here.": "O console será removido desta TV.",
        "Its pairing keys leave this TV. Pair it again with its PIN to play it here.": "A conexão local deste console será removida desta TV.",
        "It leaves Home. Settings > PSN account > Refresh consoles brings it back.": "Ele sai da tela inicial. Use Minha Conta PSN > Atualizar consoles para adicioná-lo novamente.",
        "Forget": "Remover",
        "No controller": "Nenhum controle",
        "Console": "Console",
    }
    settings = {
        "Stream": "Transmissão",
        "Controller": "Controle",
        "PSN account": "Minha Conta PSN",
        "Log": "Registros",
        "About": "Sobre o app",
        "Data saver": "Economia de dados",
        "Balanced": "Equilibrado",
        "High quality": "Alta qualidade",
        "Custom": "Personalizado",
        "Preset": "Perfil",
        "Picture and bandwidth in one choice": "Imagem e banda em um só perfil",
        "Quality": "Qualidade",
        "Resolution and frame rate together": "Resolução e taxa de quadros",
        "Codec": "Codec",
        "H.264 only: this TV's media API has no H.265 or HDR": "Somente H.264: esta TV não oferece H.265 ou HDR",
        "Bitrate": "Taxa de bits",
        "Lower it if the picture stutters": "Reduza se a imagem apresentar travamentos",
        "Smooth playback": "Suavização",
        "Hides Wi-Fi stalls, adds this much delay": "Reduz travamentos do Wi-Fi com pequeno atraso",
        "WHAT THE CONSOLE SENDS": "QUALIDADE ENVIADA PELO CONSOLE",
        "BANDWIDTH": "LARGURA DE BANDA",
        "Rumble": "Vibração",
        "Vibrate with in-game feedback": "Vibra com as ações do jogo",
        "Touchpad": "Touchpad",
        "Send touches to the console": "Envia os toques ao console",
        "CONTROLLER": "CONTROLE",
        "signed in": "conectado",
        "not signed in": "não conectado",
        "Not signed in": "Não conectado",
        "Sign in to find your consoles": "Entre na PSN para localizar seus consoles",
        "Signed in on this TV": "Conectado nesta TV",
        "Account ID only: not signed in": "Somente ID da conta: sem login",
        "and %d more": "e mais %d",
        "PLAYSTATION NETWORK": "PLAYSTATION NETWORK",
        "CONSOLES ON THIS ACCOUNT": "CONSOLES NESTA CONTA",
        "Add a PSN account": "Conectar Conta PSN",
        "Sign in on your phone; it sits next to the others": "Entre pelo celular para adicionar sua conta",
        "Hotaru ": "Play ",
        "Remote Play": "Remote Play",
        "libchiaki: real sessions and registration": "Sessões reais e registro nativo",
        "Simulated sessions (libchiaki not linked)": "Sessão simulada: motor nativo não vinculado",
        "Network": "Rede",
        "Built with": "Tecnologia",
        "Diagnostics": "Diagnóstico",
        "ABOUT": "SOBRE O APP",
        "Hotaru": "Play",
        "Open source (AGPL-3.0), built on chiaki-ng. ": "Código aberto (AGPL-3.0), baseado em libchiaki. ",
        "Source: ": "Código-fonte: ",
        "Video settings apply the next time you connect.": "As opções de vídeo valem na próxima conexão.",
        "Changes restart the stream when you close the menu.": "As alterações reiniciam a transmissão ao fechar o menu.",
        "Select + Start opens the menu while you play": "Select + Start abre o menu durante o jogo",
        "Create + Options opens the menu while you play": "Create + Opções abre o menu durante o jogo",
        "Capture + Plus opens the menu while you play": "Capture + Mais abre o menu durante o jogo",
        "Share + Options opens the menu while you play": "Share + Opções abre o menu durante o jogo",
        "Connected": "Conectado",
        "Offline: turn it on again": "Offline: ligue o controle novamente",
        "Not found: pair it with the TV": "Não encontrado: vincule à TV",
        "This controller cannot rumble on this TV": "Este controle não oferece vibração nesta TV",
        "Its touches do not reach the console on this TV": "Os toques do touchpad não chegam ao console nesta TV",
        "Version %s is available at ": "Versão %s disponível em ",
        "PlayStation Remote Play for LG webOS TVs": "Remote Play para TVs LG webOS",
        "No network": "Sem rede",
        "Disconnect before signing out": "Desconecte antes de sair da conta",
        "Sign out of %s?": "Sair de %s?",
        "The consoles found through %s leave Home. Consoles paired with a PIN keep their keys.": "Os consoles encontrados por %s serão removidos da tela inicial. Os registros locais existentes serão mantidos.",
        "Sign out": "Sair",
        "Refresh consoles": "Atualizar consoles",
        "Lists this account's consoles again": "Procura novamente os consoles desta conta",
        "Keeps the consoles paired with a PIN": "Mantém os registros locais existentes",
        "Sign in again": "Entrar novamente",
        "Sign in on your phone to use this account": "Entre pelo celular para usar esta conta",
        "Versions, network, diagnostics": "Versão, rede e diagnósticos",
    }
    register = {
        "Add a console": "Localizar console",
        "how": "Como",
        "Sign in": "Entrar",
        "Consoles": "Consoles",
        "How": "Como",
        "Console": "Console",
        "Account": "Conta",
        "Address": "Endereço",
        "Pairing": "Vinculação",
        "Ready": "Pronto",
        "SETTINGS  >  SYSTEM  >  REMOTE PLAY": "CONFIGURAÇÕES  >  SISTEMA  >  USO REMOTO",
        "Link Device": "Vincular dispositivo",
        "On your console: the PIN this TV asks for": "Entre na sua Conta PSN para localizar o console",
        "Pick how this TV reaches it. Add it both ways and it stays one console, with the local network tried first.": "Escolha como a TV se conecta. A rede local é priorizada e a PSN fica disponível para acesso remoto.",
        "LOCAL NETWORK": "REDE LOCAL",
        "With the console's PIN": "Método não disponível",
        "On this network. The quickest way in, and it can wake the console up.": "Na rede local. É o caminho mais rápido e permite ativar o console.",
        "ANYWHERE": "PELA INTERNET",
        "With your PSN account": "Com sua Conta PSN",
        "Sign in on your phone. Works from anywhere and finds every console on it.": "Entre pelo celular. Acesse de qualquer lugar e localize os consoles da conta.",
        "Which console is it?": "Qual é o console?",
        "Pick the one you are pairing.": "Escolha o console que deseja vincular.",
        "PlayStation 4": "PlayStation 4",
        "PlayStation 5": "PlayStation 5",
        "Your PSN account": "Sua Conta PSN",
        "PAIR AS": "VINCULAR COMO",
        "SIGN IN": "ENTRAR",
        "Add a PSN account": "Adicionar Conta PSN",
        "TYPE": "DIGITAR",
        "Type the account ID": "Digitar o ID da conta",
        "12 characters of base64, from another Remote Play app.": "ID de 12 caracteres em Base64, obtido em outro app Remote Play.",
        "Account ID": "ID da conta",
        "Next": "Avançar",
        "Found %s on this network, so its address is filled in. Another console? ": "Encontramos %s na rede e preenchemos o endereço. Outro console? ",
        "Type its address: Settings > Network > Connection status.": "Digite o endereço em Configurações > Rede > Status da conexão.",
        "On the console: Settings > Network > Connection status. This TV ": "No console: Configurações > Rede > Status da conexão. Esta TV ",
        "is on %s, so the start is filled in.": "está em %s, por isso o endereço inicial foi preenchido.",
        "On the console: Settings > Network > Connection status.": "No console: Configurações > Rede > Status da conexão.",
        "Where is it on your network?": "Onde está o console na rede?",
        "The pad types it, so do the remote's number keys": "Use o controle ou as teclas numéricas do controle remoto",
        "Enter the PIN it shows": "Entre na sua Conta PSN para localizar o console",
        "On the console: Settings > System > Remote Play > Link Device. The PIN stays valid for 5 minutes.": "Use sua Conta PSN para localizar e conectar o console.",
        "Pair": "Vincular",
        "Keep the Link Device screen open on the console. This takes a few seconds.": "Mantenha a tela Vincular dispositivo aberta no console. Isso leva alguns segundos.",
        "Signing in": "Entrando",
        "It is on Home now, next to your other consoles. Remote Play can start right away.": "O console já aparece na tela inicial e está pronto para o Remote Play.",
        "Start Remote Play": "Conectar Agora",
        "Back to Home": "Voltar ao início",
        "Your console": "Seu console",
        "Sign in to PlayStation Network": "Entrar na PlayStation Network",
        "Only the teal part is the code: after code=, before &cid=. Type it below.": "Copie somente o código exibido após code= e antes de &cid= e digite abaixo.",
        "Sign in with your phone": "Entrar pelo celular",
        "Scan the code with your phone's camera": "Leia o QR Code com a câmera do celular",
        "The last page stays blank. Copy the code from its address bar": "A última página fica em branco. Copie o código da barra de endereço.",
        "Code": "Código",
        "Link": "Vincular",
        "Scan with your phone's camera": "Leia com a câmera do celular",
        "Done": "Concluído",
        "Also paired with its PIN: one console, both routes": "Também disponível na rede local: um console, duas rotas",
        "Plays over PSN, from anywhere": "Jogue pela PSN de qualquer lugar",
        "%d console%s on your account": "%d console%s na sua conta",
        "No consoles on your account": "Nenhum console nesta conta",
        "They are on Home now.": "Os consoles já estão na tela inicial.",
        "Turn on Remote Play on the console, then try again.": "Ative o Uso remoto no console e tente novamente.",
        "Pairing with your %s": "Vinculando com seu %s",
        "Getting your PSN account and the consoles on it.": "Obtendo sua conta PSN e os consoles vinculados.",
        "The account list is full: sign one out in Settings first": "A lista de contas está cheia. Saia de uma conta nas Configurações.",
        "That is not an account ID: it is 12 characters of base64, like ": "ID inválido: use 12 caracteres em Base64, como ",
        "ADD A CONSOLE": "LOCALIZAR CONSOLE",
        "ADD A PSN ACCOUNT": "CONECTAR CONTA PSN",
        "Add a console: PIN or PSN account": "Conectar à PSN para localizar o console",
    }
    stream = {
        "Back to the game": "Voltar ao jogo",
        "Off": "Desativado",
        "Rumble %s": "Vibração %s",
        "off": "desativada",
        "End and sleep": "Encerrar e colocar em repouso",
        "End the session": "Encerrar sessão",
        "H.265 HDR": "H.265 HDR",
        "Over PSN": "Pela PSN",
        "Local network": "Rede local",
        "Move": "Mover",
        "Change": "Alterar",
        "Resume": "Continuar",
        "Disconnect": "Desconectar",
        "Streaming": "Transmitindo",
        "   The stream restarts with the new quality when the menu closes": "   A transmissão reinicia com a nova qualidade ao fechar o menu",
        "Smooth playback applies right away": "A suavização é aplicada imediatamente",
        "Stream quality": "Qualidade da transmissão",
        "Smooth playback": "Suavização",
        "Controller": "Controle",
    }
    dialog = {
        "Cancel": "Cancelar",
    }
    splash = {
        "Hotaru": "Play",
        "PlayStation Remote Play": "Remote Play para PS4 e PS5",
        "Starting up": "Iniciando",
    }

    for relative, mapping in [
        ("src/ui/home.c", home),
        ("src/ui/home_settings.c", settings),
        ("src/ui/register.c", register),
        ("src/ui/stream_menu.c", stream),
        ("src/ui/dialog.c", dialog),
        ("src/ui/splash.c", splash),
    ]:
        replace_literals(root, relative, mapping)


    # A LAN discovery result is only an identity/address, not a Remote Play pairing.
    # After PSN login, attach the account's PSN device UID to the uniquely matching
    # locally discovered console. The session then uses PSN credentials (no PIN).
    # PSN's attached-device endpoint can omit the account's primary PS4. Restore the
    # fallback used by the earlier working native build, but only after a successful list call.
    replace_source_once(root, "src/chiaki/session_real.c",
        "    int n = 0;\n    bool failed = false;\n",
        "    int n = 0;\n    bool failed = false;\n    bool any_list_succeeded = false;\n")
    replace_source_once(root, "src/chiaki/session_real.c",
        "        for (size_t i = 0; i < count && n < SESSION_PSN_DEVICES_MAX; i++) {\n",
        "        any_list_succeeded = true;\n"
        "        for (size_t i = 0; i < count && n < SESSION_PSN_DEVICES_MAX; i++) {\n")
    replace_source_once(root, "src/chiaki/session_real.c",
        "    free(job);\n    ev.device_count = n;",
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

    # Keep synthetic primary-PS4 identity stable across Refresh consoles. If LAN
    # discovery has exactly one PS4, attach its address/MAC; otherwise retain PSN access.
    replace_source_once(root, "src/app.c",
        "        const session_psn_device_t *d = &ev->devices[i];\n        config_host_t h;",
        "        const session_psn_device_t *d = &ev->devices[i];\n"
        "        bool synthetic_ps4 = !d->ps5 && !memcmp(d->uid, (uint8_t[32]){0}, 32) &&\n"
        "                             !strcmp(d->name, \"PS4 principal\");\n"
        "        int primary_existing = -1;\n"
        "        if (synthetic_ps4) {\n"
        "            for (int j = 0; j < config_host_count(); j++) {\n"
        "                const config_host_t *old = config_host(j);\n"
        "                if (old->via_psn && !old->is_ps5 && !uid_set(old->psn_uid) &&\n"
        "                    !memcmp(old->psn_account_id, ev->account_id, sizeof(old->psn_account_id))) {\n"
        "                    primary_existing = j;\n"
        "                    break;\n"
        "                }\n"
        "            }\n"
        "        }\n"
        "        int local_ps4 = -1, local_ps4_count = 0;\n"
        "        if (synthetic_ps4) {\n"
        "            for (int j = 0; j < g_disc.n; j++) {\n"
        "                if (!g_disc.list[j].ps5) { local_ps4 = j; local_ps4_count++; }\n"
        "            }\n"
        "        }\n"
        "        char ps4_name[64] = \"PS4 principal\";\n"
        "        config_host_t h;")
    replace_source_once(root, "src/app.c",
        "        snprintf(h.nickname, sizeof(h.nickname), \"%s\", d->name);\n"
        "        h.is_ps5 = d->ps5;",
        "        snprintf(h.nickname, sizeof(h.nickname), \"%s\", synthetic_ps4 ? ps4_name : d->name);\n"
        "        if (synthetic_ps4) {\n"
        "            const config_host_t *old = primary_existing >= 0 ? config_host(primary_existing) : NULL;\n"
        "            if (old) {\n"
        "                if (old->nickname[0]) snprintf(h.nickname, sizeof(h.nickname), \"%s\", old->nickname);\n"
        "                if (old->addr[0]) snprintf(h.addr, sizeof(h.addr), \"%s\", old->addr);\n"
        "                memcpy(h.server_mac, old->server_mac, sizeof(h.server_mac));\n"
        "            }\n"
        "            if (local_ps4_count == 1) {\n"
        "                const session_found_t *f = &g_disc.list[local_ps4];\n"
        "                if (!old && f->name[0]) snprintf(h.nickname, sizeof(h.nickname), \"%s\", f->name);\n"
        "                snprintf(h.addr, sizeof(h.addr), \"%s\", f->addr);\n"
        "                uint8_t mac[6];\n"
        "                if (discovery_copy_mac(f->host_id, mac)) memcpy(h.server_mac, mac, sizeof(mac));\n"
        "            }\n"
        "            if (!h.addr[0]) snprintf(h.addr, sizeof(h.addr), \"%s\", \"psn:primary-ps4\");\n"
        "        }\n"
        "        h.is_ps5 = d->ps5;")
    replace_source_once(root, "src/app.c",
        "        int idx = config_host_find(&h);\n        bool ok;",
        "        int idx = primary_existing >= 0 ? primary_existing : config_host_find(&h);\n"
        "        bool ok;")
    replace_source_once(root, "src/app.c",
        "            config_host_t cur = *config_host(idx); /* keep keys/address already stored for this uid */\n"
        "            snprintf(cur.nickname, sizeof(cur.nickname), \"%s\", d->name);",
        "            config_host_t cur = *config_host(idx); /* keep existing keys and local identity */\n"
        "            snprintf(cur.nickname, sizeof(cur.nickname), \"%s\", h.nickname);\n"
        "            if (synthetic_ps4) {\n"
        "                snprintf(cur.addr, sizeof(cur.addr), \"%s\", h.addr);\n"
        "                memcpy(cur.server_mac, h.server_mac, sizeof(cur.server_mac));\n"
        "            }")
    replace_source_once(root, "src/app.c",
        "static bool has_lan(const config_host_t *c) { return c->addr[0] != '\\0'; }\n"
        "static bool has_psn(const config_host_t *c) { return c->via_psn && (uid_set(c->psn_uid) || !c->addr[0]); }\n",
        "static bool has_lan(const config_host_t *c) {\n"
        "    return strcmp(c->addr, \"psn:primary-ps4\") != 0 && c->addr[0] != '\\0';\n"
        "}\n"
        "static bool has_psn(const config_host_t *c) {\n"
        "    return c->via_psn && (!c->is_ps5 || uid_set(c->psn_uid));\n"
        "}\n"
        "static bool bytes_set(const uint8_t *p, size_t n) {\n"
        "    for (size_t i = 0; i < n; i++) if (p[i]) return true;\n"
        "    return false;\n"
        "}\n"
        "static bool has_pairing_keys(const config_host_t *c) {\n"
        "    return bytes_set(c->rp_regist_key, sizeof(c->rp_regist_key)) &&\n"
        "           bytes_set(c->rp_key, sizeof(c->rp_key));\n"
        "}\n")
    replace_source_once(root, "src/app.c",
        "        h->route = !lan || (psn && psn->prefer_psn) ? ROUTE_PSN : ROUTE_LAN; /* the PIN pairing first */",
        "        h->route = !lan || (psn && (psn->prefer_psn || !has_pairing_keys(lan)))\n"
        "                       ? ROUTE_PSN : ROUTE_LAN; /* PSN when no local pairing keys exist */")

    # New console registration is PSN-only. The separate login-PIN event used by a
    # console during session authentication remains supported and is not a pairing option.
    replace_source_once(root, "src/ui/register.c",
        "void ui_register_open(void) { register_open_at(REG_METHOD); }",
        "void ui_register_open(void) { register_open_at(REG_PSN); }")

    replace_source_once(root, "src/app.c",
        'static void host_states(void) { (void)host_states_changed(); }\n',
        r'''static void host_states(void) { (void)host_states_changed(); }

''' + r'''/* A PSN entry can be matched to the console already answering discovery. The match is
 * deliberately conservative: unique exact name first; otherwise only one PS4/PS5 on
 * each side. This never guesses between multiple consoles of the same generation. */
static bool discovery_claimed(int found) {
    for (int e = 0; e < config_host_count(); e++) {
        const config_host_t *c = config_host(e);
        bool by_mac = false;
        /* A PSN-only entry can carry a MAC without being LAN-paired. Only an entry
         * with a real LAN address may reserve a discovery result from being merged. */
        if (found_index(c, &by_mac) == found && has_lan(c)) return true;
    }
    return false;
}

static bool discovery_copy_mac(const char *hex, uint8_t mac[6]) {
    unsigned int b[6];
    if (!hex || strlen(hex) != 12 ||
        sscanf(hex, "%2x%2x%2x%2x%2x%2x", &b[0], &b[1], &b[2], &b[3], &b[4], &b[5]) != 6)
        return false;
    for (int i = 0; i < 6; i++) {
        if (b[i] > 255) return false;
        mac[i] = (uint8_t)b[i];
    }
    return true;
}

static bool psn_discovery_merge(void) {
    bool changed = false;
    bool assigned[SESSION_FOUND_MAX] = { false };
    for (int e = 0; e < config_host_count(); e++) {
        const config_host_t *c = config_host(e);
        if (!psn_only(c)) continue;

        int exact = -1, exact_count = 0, candidate = -1, candidate_count = 0;
        for (int j = 0; j < g_disc.n; j++) {
            const session_found_t *f = &g_disc.list[j];
            if (assigned[j] || f->ps5 != c->is_ps5 || discovery_claimed(j)) continue;
            candidate = j;
            candidate_count++;
            if (c->nickname[0] && f->name[0] && !strcasecmp(c->nickname, f->name)) {
                exact = j;
                exact_count++;
            }
        }

        int chosen = exact_count == 1 ? exact : -1;
        if (exact_count == 0 && candidate_count == 1) {
            int psn_kind_count = 0;
            for (int k = 0; k < config_host_count(); k++) {
                const config_host_t *p = config_host(k);
                if (psn_only(p) && p->is_ps5 == c->is_ps5) psn_kind_count++;
            }
            if (psn_kind_count == 1) chosen = candidate;
        }
        if (chosen < 0) continue;

        const session_found_t *f = &g_disc.list[chosen];
        config_host_t upd = *c;
        snprintf(upd.addr, sizeof(upd.addr), "%s", f->addr);
        uint8_t mac[6];
        if (discovery_copy_mac(f->host_id, mac)) memcpy(upd.server_mac, mac, sizeof(mac));
        if (config_host_update(e, &upd)) {
            assigned[chosen] = true;
            changed = true;
            log_event(LOG_OK, "HOST", "%s matched to PSN device on the local network (%s)",
                      upd.nickname[0] ? upd.nickname : "Console", upd.addr);
        }
    }
    return changed;
}
''')

    replace_source_once(root, "src/app.c",
        '    if (follow_moves()) {\n'
        '        config_save();\n'
        '        hosts_sync();\n'
        '        notify(APP_CHANGED_HOSTS);\n'
        '    }\n'
        '    if (host_states_changed()) notify(APP_CHANGED_STATE);',
        '    bool merged = psn_discovery_merge();\n'
        '    bool moved = follow_moves();\n'
        '    if (merged || moved) {\n'
        '        config_save();\n'
        '        hosts_sync();\n'
        '        notify(APP_CHANGED_HOSTS);\n'
        '    }\n'
        '    if (host_states_changed()) notify(APP_CHANGED_STATE);')

    replace_source_once(root, "src/app.c",
        '    if (added) {\n'
        '        config_save();\n'
        '        int sel_entry =\n',
        '    bool merged = psn_discovery_merge();\n'
        '    if (added || merged) {\n'
        '        config_save();\n'
        '        int sel_entry =\n')

    # Match the Android APK's electric-blue visual identity, not Hotaru's teal PSN palette.
    theme_path = root / "src/ui/theme.h"
    theme = theme_path.read_text(encoding="utf-8")
    palette = {
        "0x0f1f40": "0x071a42",
        "0x04060b": "0x020617",
        "0x080d17": "0x06122c",
        "0x222e4b": "0x102b5c",
        "0x2a3756": "0x17417e",
        "0x0070d1": "0x006bff",
        "0x3592ff": "0x27b9ff",
        "0x004496": "0x003d9c",
        "0x2bd2c4": "0x087de0",
        "0x0b6f9c": "0x064caa",
        "0x5fe0d2": "0x51bfff",
        "0x1d57b8": "0x064caa",
        "0x0e6b78": "0x142c70",
        "0x24324f": "0x15284e",
    }
    for before, after in palette.items():
        theme = theme.replace(before, after)
    theme_path.write_text(theme, encoding="utf-8")

    # Replace the original firefly/controller mark with Play's N glyph.
    logo_path = root / "src/ui/logo.c"
    logo = logo_path.read_text(encoding="utf-8")
    start = logo.index("static void draw_glyph(")
    brace = logo.index("{", start)
    depth = 0
    end = None
    for pos in range(brace, len(logo)):
        if logo[pos] == "{":
            depth += 1
        elif logo[pos] == "}":
            depth -= 1
            if depth == 0:
                end = pos + 1
                break
    if end is None:
        raise RuntimeError("Could not locate logo glyph function")
    replacement = r'''static void draw_glyph(lv_obj_t *cv, lv_coord_t size) {
    float k = (float)size / 512.0f;
#define S(v) ((lv_coord_t)((v) * k + 0.5f))
    lv_draw_line_dsc_t line;
    lv_draw_line_dsc_init(&line);
    line.color = lv_color_white();
    line.width = S(42);
    if (line.width < 2) line.width = 2;
    line.round_start = 1;
    line.round_end = 1;
    line.opa = LV_OPA_COVER;
    lv_point_t n_mark[] = {
        { S(134), S(368) }, { S(134), S(144) },
        { S(378), S(368) }, { S(378), S(144) }
    };
    lv_canvas_draw_line(cv, n_mark, 2, &line);
    lv_canvas_draw_line(cv, n_mark + 1, 3, &line);
#undef S
}'''
    logo = logo[:start] + replacement + logo[end:]
    logo_path.write_text(logo, encoding="utf-8")

    # Give Play its own persistent settings/log namespace and source link.
    config_path = root / "src/config/config.c"
    config = config_path.read_text(encoding="utf-8")
    config = config.replace('"hotaru.conf"', '"play.conf"')
    config = config.replace('"/tmp/hotaru"', '"/tmp/play"')
    config = config.replace('"HOTARU_CONFIG_DIR"', '"NOVAPLAY_CONFIG_DIR"')
    config_path.write_text(config, encoding="utf-8")

    log_path = root / "src/log.c"
    if log_path.exists():
        log_text = log_path.read_text(encoding="utf-8").replace("/tmp/hotaru.log", "/tmp/play.log")
        log_path.write_text(log_text, encoding="utf-8")

    splash_path = root / "src/ui/splash.c"
    splash_text = splash_path.read_text(encoding="utf-8").replace("HOTARU_SPLASH_MS", "NOVAPLAY_SPLASH_MS")
    splash_path.write_text(splash_text, encoding="utf-8")

    app_path = root / "src/app.c"
    app_text = app_path.read_text(encoding="utf-8").replace(
        '"This TV cannot play video"', '"Esta TV não consegue reproduzir vídeo"'
    )
    app_path.write_text(app_text, encoding="utf-8")

    internal = root / "src/ui/home_internal.h"
    if internal.exists():
        data = internal.read_text(encoding="utf-8")
        data = re.sub(r'#define HOME_SOURCE_URL\s+"[^"]+"',
                      '#define HOME_SOURCE_URL "https://github.com/upholdmoney96-max/PS4-AutoConnect"',
                      data)
        internal.write_text(data, encoding="utf-8")

    write_icon(root)

    # Verify both launcher assets that appinfo.json points to, not just the source artwork.
    for asset_key in ("icon", "largeIcon"):
        asset = root / "assets" / info[asset_key]
        if not asset.is_file():
            raise RuntimeError(f"Missing launcher asset: {asset}")
        with Image.open(asset) as im:
            if im.size != (512, 512) or im.mode not in ("RGB", "RGBA"):
                raise RuntimeError(f"Invalid {asset_key}: {im.size} {im.mode}")

    # Assert the actual package identity and the key branded strings before CI builds.
    final_info = json.loads(info_path.read_text(encoding="utf-8"))
    assert final_info["id"] == APP_ID and final_info["title"] == APP_TITLE
    assert "Play" in (root / "src/ui/splash.c").read_text(encoding="utf-8")
    assert "Conectar Agora" in (root / "src/ui/home.c").read_text(encoding="utf-8")
    assert "Minha Conta PSN" in (root / "src/ui/home_settings.c").read_text(encoding="utf-8")
    app_source = (root / "src/app.c").read_text(encoding="utf-8")
    session_source = (root / "src/chiaki/session_real.c").read_text(encoding="utf-8")
    register_source = (root / "src/ui/register.c").read_text(encoding="utf-8")
    assert "psn_discovery_merge" in app_source
    assert "PS4 principal" in app_source and "any_list_succeeded" in session_source
    assert "void ui_register_open(void) { register_open_at(REG_PSN); }" in register_source
    assert "void ui_register_open(void) { register_open_at(REG_METHOD); }" not in register_source
    assert (root / "LICENSE").is_file() and (root / "THIRD_PARTY_NOTICES.md").is_file()
    print(f"Play patch applied to Hotaru {HOTARU_SHA}: {APP_ID} {APP_VERSION}")


if __name__ == "__main__":
    main()
