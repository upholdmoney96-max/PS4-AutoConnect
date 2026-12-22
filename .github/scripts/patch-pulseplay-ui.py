from pathlib import Path
import json
import shutil
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("chiaki-lg")
ui = ROOT / "src/ui.c"
src = ui.read_text(encoding="utf-8")
start = src.index("static void render_setup_screen(")
# Replace only render_setup_screen; preserve settings enums, option tables,
# and every helper that follows it in upstream ui.c.
brace = src.index("{", start)
depth = 0
end = None
for pos in range(brace, len(src)):
    if src[pos] == "{":
        depth += 1
    elif src[pos] == "}":
        depth -= 1
        if depth == 0:
            end = pos + 1
            break
if end is None:
    raise SystemExit("Could not locate end of render_setup_screen")

replacement = r'''
static void render_setup_screen(SDL_Renderer *r, const char *status,
                                const char *ip, int focus,
                                const char *msg,
                                bool has_keys,
                                bool can_import,
                                bool can_connect,
                                bool show_keypad)
{
    (void)status;
    const int sw = 1920, sh = 1080;
    set_color(r, 0x03, 0x06, 0x16, 0xff);
    fill_rect(r, 0, 0, sw, sh);

    /* PulsePlay's own visual language: layered orbital bands, not Chiaki's
       former setup wizard. */
    set_color(r, 0x05, 0x0d, 0x28, 0xff);
    fill_rounded_rect(r, 28, 22, 1864, 1036, 30);
    set_color(r, 0x00, 0x2b, 0x70, 0xff);
    fill_rect(r, 28, 22, 8, 1036);
    set_color(r, 0x00, 0x82, 0xff, 0xff);
    fill_rect(r, 36, 22, 188, 5);
    set_color(r, 0x22, 0x12, 0x62, 0xff);
    fill_rect(r, 36, 1028, 1848, 3);

    /* Header */
    set_color(r, 0x08, 0x16, 0x39, 0xff);
    fill_rounded_rect(r, 56, 48, 1808, 112, 20);
    set_color(r, 0x00, 0x9d, 0xff, 0xff);
    fill_rounded_rect(r, 78, 70, 68, 68, 18);
    set_color(r, 0x03, 0x06, 0x16, 0xff);
    draw_text_centered(r, 112, 93, "P", 5);
    set_color(r, 0xf1, 0xf6, 0xff, 0xff);
    draw_text(r, 172, 68, "PULSEPLAY", 5);
    set_color(r, 0x7c, 0xa8, 0xe8, 0xff);
    draw_text(r, 174, 118, "REMOTE PLAY  /  PS4 + PS5", 2);

    set_color(r, can_connect ? 0x00 : 0xf0,
                 can_connect ? 0xd8 : 0x9c,
                 can_connect ? 0x78 : 0x35, 0xff);
    fill_rounded_rect(r, 1450, 82, 360, 44, 18);
    set_color(r, 0x04, 0x0a, 0x1e, 0xff);
    draw_text_centered(r, 1630, 98,
        can_connect ? "CONSOLE PRONTO" : "AGUARDANDO CONFIGURACAO", 2);

    /* Left feature / account card */
    set_color(r, 0x0a, 0x1b, 0x43, 0xff);
    fill_rounded_rect(r, 72, 190, 830, 650, 28);
    set_color(r, 0x00, 0x5f, 0xd8, 0xff);
    fill_rect(r, 72, 220, 6, 585);
    set_color(r, 0x12, 0x2e, 0x68, 0xff);
    fill_rounded_rect(r, 116, 236, 742, 210, 24);
    set_color(r, 0x18, 0x6f, 0xff, 0xff);
    fill_rounded_rect(r, 146, 270, 112, 112, 28);
    set_color(r, 0xf3, 0xf7, 0xff, 0xff);
    draw_text_centered(r, 202, 308, "P", 8);
    set_color(r, 0xf2, 0xf6, 0xff, 0xff);
    draw_text(r, 292, 275, "SEU CONSOLE", 3);
    set_color(r, 0x8f, 0xb7, 0xef, 0xff);
    draw_text(r, 292, 326, "JOGUE NA TV COM CONTROLE TOTAL", 2);
    draw_text(r, 292, 364, "STREAMING LOCAL DE BAIXA LATENCIA", 2);

    /* Account / credential cards */
    set_color(r, 0x0d, 0x23, 0x53, 0xff);
    fill_rounded_rect(r, 116, 478, 742, 112, 18);
    set_color(r, 0x00, 0x9d, 0xff, 0xff);
    fill_rect(r, 116, 478, 5, 112);
    set_color(r, 0xf2, 0xf6, 0xff, 0xff);
    draw_text(r, 148, 500, "CONTA PLAYSTATION", 2);
    set_color(r, 0x8f, 0xb7, 0xef, 0xff);
    draw_text(r, 148, 540, "PSN: CONFIGURACAO LOCAL", 2);

    set_color(r, 0x0d, 0x23, 0x53, 0xff);
    fill_rounded_rect(r, 116, 612, 742, 112, 18);
    set_color(r, has_keys ? 0x00 : 0xf0,
                 has_keys ? 0xd8 : 0x9c,
                 has_keys ? 0x78 : 0x35, 0xff);
    fill_rect(r, 116, 612, 5, 112);
    set_color(r, 0xf2, 0xf6, 0xff, 0xff);
    draw_text(r, 148, 634, "CHAVES DE REGISTRO", 2);
    set_color(r, 0x8f, 0xb7, 0xef, 0xff);
    draw_text(r, 148, 674, has_keys ? "CHAVES IMPORTADAS" : "AGUARDANDO ARQUIVO CHIAKI", 2);

    set_color(r, 0x00, 0x82, 0xff, 0xff);
    draw_text(r, 116, 774, "PULSEPLAY  |  CONECTE-SE E CONTINUE", 2);

    /* Right console panel */
    set_color(r, 0x08, 0x16, 0x39, 0xff);
    fill_rounded_rect(r, 930, 190, 918, 650, 28);
    set_color(r, 0x16, 0x2d, 0x60, 0xff);
    draw_text(r, 986, 232, "LOCALIZAR / CONECTAR CONSOLE", 3);
    set_color(r, 0x7c, 0xa8, 0xe8, 0xff);
    draw_text(r, 986, 282, "INFORME O IP DO PS4 OU PS5 NA SUA REDE", 2);

    bool ip_focus = (focus == 0) || show_keypad;
    draw_input_box(r, 986, 326, 806, 78, ip, ip ? (int)strlen(ip) : 0, ip_focus);

    if (show_keypad) {
        set_color(r, 0x7c, 0xa8, 0xe8, 0xff);
        draw_text(r, 986, 430, "TECLADO NUMERICO", 2);
        static const char *KEYS[12] = {
            "1","2","3","4","5","6","7","8","9",".","0","DEL"
        };
        const int kw = 142, kh = 60, gap = 14;
        for (int i = 0; i < 12; i++) {
            int row = i / 3, col = i % 3;
            draw_button(r, 986 + col * (kw + gap), 466 + row * (kh + 12),
                        kw, kh, KEYS[i], focus == i + 1, true);
        }
        draw_button(r, 986, 466 + 4 * (kh + 12), 454, 58,
                    "CONFIRMAR IP", focus == 15, true);
    } else {
        draw_button(r, 986, 438, 388, 82, "IMPORTAR CHAVES",
                    focus == 13, can_import);
        draw_button(r, 1400, 438, 392, 82, "INICIAR REMOTE PLAY",
                    focus == 14, can_connect);
        draw_button(r, 986, 548, 806, 68, "CONFIGURACOES",
                    focus == 16, true);

        set_color(r, 0x7c, 0xa8, 0xe8, 0xff);
        draw_text(r, 986, 662, "DICA", 2);
        set_color(r, 0xf2, 0xf6, 0xff, 0xff);
        draw_text(r, 986, 704, has_keys
            ? "IP SALVO E CHAVES PRONTAS: INICIE O REMOTE PLAY."
            : "IMPORTE O CHIAKI-SETTINGS.JSON PARA CARREGAR AS CHAVES.", 2);
    }

    /* Bottom status strip */
    set_color(r, 0x06, 0x10, 0x2b, 0xff);
    fill_rounded_rect(r, 72, 870, 1776, 118, 22);
    set_color(r, 0x00, 0x8f, 0xff, 0xff);
    fill_rect(r, 100, 900, 5, 58);
    set_color(r, 0xf2, 0xf6, 0xff, 0xff);
    draw_text(r, 132, 894, "PULSEPLAY", 2);
    set_color(r, 0x8f, 0xb7, 0xef, 0xff);
    draw_text(r, 132, 934, "SEU PS4 NA TELA GRANDE", 2);
    if (msg && msg[0]) {
        set_color(r, 0x00, 0xc8, 0x86, 0xff);
        draw_text(r, 820, 912, msg, 2);
    } else {
        set_color(r, 0x8f, 0xb7, 0xef, 0xff);
        draw_text(r, 820, 912, "SETAS: NAVEGAR     OK: SELECIONAR     BACK: VOLTAR", 2);
    }
}
'''
src = src[:start] + replacement + "\n\n" + src[end:]

# Rebrand the loading / status screen.
src = src.replace('"CHIAKI", 3', '"PULSEPLAY", 3')
src = src.replace('"Please wait", 2', '"AGUARDE", 2')
ui.write_text(src, encoding="utf-8")

# Rebrand package identity and point it at the new art.
info = ROOT / "packaging/appinfo.json"
data = json.loads(info.read_text(encoding="utf-8"))
data["id"] = "com.pulseplay.remote"
data["title"] = "PulsePlay"
data["appDescription"] = "PulsePlay - Remote Play para PS4 e PS5"
data["version"] = "2.0.0"
data["vendor"] = "PulsePlay"
data["bgColor"] = "#030616"
data["iconColor"] = "#007BFF"
data["splashColor"] = "#030616"
info.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# Generate original PulsePlay artwork during CI (no upstream artwork reused).
art = ROOT / "packaging"
art.mkdir(parents=True, exist_ok=True)
font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font_regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

icon = Image.new("RGB", (512, 512), (3, 6, 22))
pix = icon.load()
for y in range(512):
    for x in range(512):
        glow = max(0.0, 1.0 - (((x-260)**2 + (y-220)**2) ** 0.5) / 430)
        pix[x, y] = (int(3+10*glow), int(7+28*glow), int(24+95*glow))
d = ImageDraw.Draw(icon)
d.rounded_rectangle((24, 24, 488, 488), radius=110, outline=(0, 158, 255), width=14)
d.ellipse((90, 75, 422, 407), outline=(0, 112, 255), width=12)
d.arc((58, 52, 454, 448), 205, 335, fill=(155, 45, 255), width=16)
f = ImageFont.truetype(font_bold, 270)
bbox = d.textbbox((0,0), "P", font=f)
d.text(((512-(bbox[2]-bbox[0]))/2, 70), "P", font=f, fill=(245, 250, 255), stroke_width=2, stroke_fill=(0, 145, 255))
icon.save(art / "icon.png", optimize=True)
icon.resize((512,512)).save(art / "largeIcon.png", optimize=True)

cover = Image.new("RGB", (1920,1080), (3,6,22))
cp = cover.load()
for y in range(1080):
    for x in range(1920):
        g = max(0.0, 1.0 - (((x-1450)**2 + (y-450)**2) ** 0.5) / 1250)
        cp[x,y] = (int(3+4*g), int(7+24*g), int(22+95*g))
cd = ImageDraw.Draw(cover)
for k in range(6):
    cd.arc((760-k*45, 40-k*35, 2010+k*40, 1000+k*35), 185, 345, fill=(0, max(40,150-k*15), 255), width=5)
cd.rounded_rectangle((120,140,560,580), radius=90, fill=(7,24,68), outline=(0,145,255), width=12)
cf = ImageFont.truetype(font_bold, 330)
bb = cd.textbbox((0,0), "P", font=cf)
cd.text(((680-(bb[2]-bb[0]))/2+0, 150), "P", font=cf, fill=(245,250,255), stroke_width=3, stroke_fill=(0,145,255))
title = ImageFont.truetype(font_bold, 126)
sub = ImageFont.truetype(font_regular, 42)
cd.text((650, 260), "PULSEPLAY", font=title, fill=(245,250,255), stroke_width=2, stroke_fill=(0,90,220))
cd.text((660, 425), "REMOTE PLAY  /  PS4 + PS5", font=sub, fill=(125,185,255))
cd.rounded_rectangle((650, 590, 1700, 760), radius=34, fill=(7,20,54), outline=(0,110,230), width=6)
cd.text((710, 640), "SEU CONSOLE NA TELA GRANDE", font=ImageFont.truetype(font_bold, 48), fill=(235,245,255))
# Controller silhouette, intentionally generic.
cd.rounded_rectangle((1130, 825, 1670, 990), radius=75, fill=(8,14,32), outline=(0,130,255), width=8)
cd.ellipse((1210, 870, 1290, 950), fill=(20,34,65), outline=(120,180,255), width=5)
cd.ellipse((1490, 870, 1570, 950), fill=(20,34,65), outline=(120,180,255), width=5)
cover.save(art / "pulseplay-cover.png", optimize=True)
print("Applied PulsePlay 2.0.0 dashboard, original icon and cover.")
