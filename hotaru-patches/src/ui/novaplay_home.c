/* NovaPlay's own TV dashboard. Hotaru supplies the native webOS/Chiaki engine;
 * this file supplies the PS4 AutoConnect layout and navigation. */
#include "novaplay_home.h"

#include <stdio.h>
#include <string.h>

#include "../app.h"
#include "../net/novaplay_import_server.h"
#include "art.h"
#include "home_internal.h"
#include "register.h"
#include "qr.h"
#include "theme.h"

enum { NAV_HOME, NAV_FIND, NAV_IMPORT, NAV_PSN, NAV_SETTINGS, NAV_TUTORIAL, NAV_ABOUT, NAV_COUNT };

typedef struct {
    lv_obj_t *root, *sidebar, *brand, *brand_sub, *nav[NAV_COUNT];
    lv_obj_t *main_title, *subtitle, *card, *console_art, *console_name, *features;
    lv_obj_t *connect, *connect_label, *status_box, *status_dot, *status_title, *status_text;
    lv_obj_t *footer, *footer_text, *detail;
    int focus, console_art_kind;
    bool active, detail_open;
    lv_timer_t *timer;
} novaplay_view_t;

static novaplay_view_t V;

static lv_obj_t *panel(lv_obj_t *parent, int x, int y, int w, int h, uint32_t color, int radius) {
    lv_obj_t *o = lv_obj_create(parent);
    lv_obj_remove_style_all(o);
    lv_obj_set_pos(o, x, y);
    lv_obj_set_size(o, w, h);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_radius(o, radius, 0);
    lv_obj_set_style_bg_color(o, lv_color_hex(color), 0);
    lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
    return o;
}

static lv_obj_t *label(lv_obj_t *parent, int x, int y, int w, const char *value,
                       const lv_font_t *font, uint32_t color) {
    lv_obj_t *o = lv_label_create(parent);
    lv_label_set_text(o, value);
    lv_obj_set_pos(o, x, y);
    if (w > 0) lv_obj_set_width(o, w);
    lv_label_set_long_mode(o, LV_LABEL_LONG_DOT);
    lv_obj_set_style_text_font(o, font, 0);
    lv_obj_set_style_text_color(o, lv_color_hex(color), 0);
    return o;
}

static void nav_paint(void) {
    static const uint32_t idle = 0x0a1734;
    for (int i = 0; i < NAV_COUNT; i++) {
        bool on = i == V.focus;
        lv_obj_set_style_bg_color(V.nav[i], lv_color_hex(on ? 0x0757da : idle), 0);
        lv_obj_set_style_bg_opa(V.nav[i], on ? LV_OPA_COVER : LV_OPA_20, 0);
        lv_obj_set_style_border_color(V.nav[i], lv_color_hex(on ? 0x22b7ff : 0x18366f), 0);
        lv_obj_set_style_border_width(V.nav[i], on ? 3 : 1, 0);
        lv_obj_set_style_shadow_color(V.nav[i], lv_color_hex(0x087cff), 0);
        lv_obj_set_style_shadow_width(V.nav[i], on ? 28 : 0, 0);
        lv_obj_set_style_shadow_opa(V.nav[i], on ? LV_OPA_70 : LV_OPA_TRANSP, 0);
    }
    bool connect_on = V.focus == NAV_COUNT;
    lv_obj_set_style_border_width(V.connect, connect_on ? 4 : 3, 0);
    lv_obj_set_style_shadow_width(V.connect, connect_on ? 44 : 18, 0);
}

static void console_refresh(void) {
    const app_host_t *host = app_host(app_selected());
    if (host) {
        lv_label_set_text(V.console_name, host->name);
        int art_kind = host->ps5 ? 1 : 0;
        if (V.console_art_kind != art_kind) {
            art_id_t id = art_console(host->ps5);
            lv_obj_t *img = art_create(V.card, id, 390);
            if (img) {
                lv_obj_set_pos(img, 50, 55);
                if (V.console_art) lv_obj_del(V.console_art);
                V.console_art = img;
                V.console_art_kind = art_kind;
            }
        }
        char line[192];
        const char *state = host->state == HOST_READY ? "Console encontrado na rede"
                          : host->state == HOST_STANDBY ? "Console em modo de repouso"
                          : host->state == HOST_OFFLINE ? (host->psn ? "Fora da rede local — disponível pela PSN"
                                                                      : "Console ainda não localizado")
                          : host->lan ? "Console cadastrado — verificando rede"
                                      : "Console vinculado à conta PSN";
        snprintf(line, sizeof(line), "%s  •  %s", host->ps5 ? "PlayStation 5" : "PlayStation 4", host->addr);
        lv_label_set_text(V.status_title, state);
        lv_label_set_text(V.status_text, line);
        lv_obj_set_style_bg_color(V.status_dot,
            lv_color_hex(host->state == HOST_READY ? COL_OK :
                         host->state == HOST_STANDBY ? COL_WARN : COL_INFO), 0);
    } else {
        lv_label_set_text(V.console_name, "Nenhum console cadastrado");
        if (V.console_art) { lv_obj_del(V.console_art); V.console_art = NULL; }
        V.console_art_kind = -1;
        lv_label_set_text(V.status_title, app_found_count() ? "Console detectado na rede" : "Aguardando localizar seu PS4");
        lv_label_set_text(V.status_text, app_found_count() ? "Abra Localizar Console para adicionar o dispositivo"
                                                           : "Use Localizar Console ou importe seu arquivo Chiaki");
        lv_obj_set_style_bg_color(V.status_dot, lv_color_hex(COL_WARN), 0);
    }

    if (app_conn_state() == CONN_CONNECTING) {
        lv_label_set_text(V.connect_label, "Conectando ao console...");
    } else if (app_conn_state() == CONN_STREAMING) {
        lv_label_set_text(V.connect_label, "Sessão em andamento");
    } else {
        lv_label_set_text(V.connect_label, host ? "Conectar ao PS4" : "Localizar e conectar");
    }
}

static void show_detail(const char *title, const char *body) {
    if (V.detail) lv_obj_del(V.detail);
    V.detail = panel(V.root, 455, 160, 1390, 790, 0x07142e, 28);
    lv_obj_set_style_border_color(V.detail, lv_color_hex(0x0e83ff), 0);
    lv_obj_set_style_border_width(V.detail, 2, 0);
    label(V.detail, 58, 48, 1260, title, FONT_HERO, 0xf3f7ff);
    lv_obj_t *txt = label(V.detail, 60, 150, 1240, body, FONT_BODY, 0xb5c9ef);
    lv_label_set_long_mode(txt, LV_LABEL_LONG_WRAP);
    lv_obj_set_height(txt, 410);
    lv_obj_t *back = panel(V.detail, 60, 650, 360, 84, 0x0757da, 18);
    label(back, 0, 22, 360, "VOLTAR  •  OK", FONT_HEADING, 0xffffff);
    V.detail_open = true;
}

static void show_import(void) {
    if (V.detail) { lv_obj_del(V.detail); V.detail = NULL; }
    V.detail = panel(V.root, 455, 160, 1390, 790, 0x07142e, 28);
    lv_obj_set_style_border_color(V.detail, lv_color_hex(0x0e83ff), 0);
    lv_obj_set_style_border_width(V.detail, 2, 0);
    label(V.detail, 58, 48, 1260, "Importar Chiaki Settings", FONT_HERO, 0xf3f7ff);
    char ifname[32] = "", ip[64] = "", url[192] = "";
    bool network = app_local_ip(ifname, sizeof(ifname), ip, sizeof(ip));
    bool server = novaplay_import_server_running();
    if (network && server) {
        snprintf(url, sizeof(url), "http://%s:8765/%s", ip, novaplay_import_server_token());
        lv_obj_t *txt = label(V.detail, 60, 160, 770,
            "1. Conecte o celular à mesma rede Wi-Fi da TV.\n\n"
            "2. Leia o QR Code ou abra o endereço ao lado no navegador do celular.\n\n"
            "3. Selecione o arquivo chiaki-settings.json exportado pelo seu app Android e toque em Enviar.\n\n"
            "A NovaPlay valida as chaves e adiciona os consoles encontrados. O login PSN, quando necessário, é feito separadamente.",
            FONT_BODY, 0xb5c9ef);
        lv_label_set_long_mode(txt, LV_LABEL_LONG_WRAP);
        lv_obj_set_height(txt, 390);
        lv_obj_t *qr = ui_qr(V.detail, url, 280);
        lv_obj_set_pos(qr, 965, 190);
        label(V.detail, 60, 580, 820, url, FONT_SMALL, 0x62b9ff);
        label(V.detail, 965, 500, 300, "ABRA NO CELULAR", FONT_CAPTION, 0xd8e8ff);
    } else {
        const char *msg = !network ? "A TV ainda não tem uma conexão de rede local ativa."
                                  : "O servidor local de importação não iniciou. Reinicie o aplicativo e tente novamente.";
        lv_obj_t *txt = label(V.detail, 60, 180, 1180, msg, FONT_BODY, 0xffc56a);
        lv_label_set_long_mode(txt, LV_LABEL_LONG_WRAP);
        lv_obj_set_height(txt, 180);
    }
    lv_obj_t *back = panel(V.detail, 60, 670, 360, 76, 0x0757da, 18);
    label(back, 0, 20, 360, "VOLTAR  •  OK", FONT_HEADING, 0xffffff);
    V.detail_open = true;
}

static void activate(void) {
    switch (V.focus) {
        case NAV_HOME:
            V.detail_open = false;
            if (V.detail) { lv_obj_del(V.detail); V.detail = NULL; }
            console_refresh();
            break;
        case NAV_FIND:
            ui_register_open();
            break;
        case NAV_IMPORT:
            show_import();
            break;
        case NAV_PSN:
            ui_register_open_psn_add();
            break;
        case NAV_SETTINGS:
            novaplay_home_show(false);
            home_open_settings_panel(SET_STREAM);
            break;
        case NAV_TUTORIAL:
            show_detail("Como conectar seu PlayStation",
                "1. Ative o Uso remoto no PS4: Configurações > Configurações de conexão do Uso remoto.\n\n"
                "2. Em Localizar Console, escolha a conexão pela rede local ou entre na sua conta PSN.\n\n"
                "3. Para parear por PIN, mantenha a tela Link Device aberta no console e informe o código exibido.\n\n"
                "4. Depois que o console aparecer na tela inicial, selecione Conectar ao PS4. "
                "Use um controle DualShock 4 pareado à TV para jogar.");
            break;
        case NAV_ABOUT:
            show_detail("NovaPlay",
                "NovaPlay é o cliente Remote Play para sua TV LG webOS.\n\n"
                "Motor nativo de conexão: libchiaki / chiaki-ng.\n"
                "Interface: NovaPlay PS4 AutoConnect.\n\n"
                "O acesso à PSN é feito pelo fluxo oficial de autenticação. O pareamento por PIN continua disponível "
                "quando o console solicitar registro local.");
            break;
    }
}

static void connect_selected(void) {
    if (app_host_count() <= 0) {
        ui_register_open();
        return;
    }
    app_connect();
    console_refresh();
}

static void timer_refresh(lv_timer_t *timer) {
    (void)timer;
    if (V.root && V.active && !V.detail_open) console_refresh();
}

void novaplay_home_create(lv_obj_t *parent) {
    memset(&V, 0, sizeof(V));
    V.focus = NAV_HOME;
    V.console_art_kind = -1;
    V.active = true;
    V.root = lv_obj_create(parent);
    lv_obj_remove_style_all(V.root);
    lv_obj_set_size(V.root, LV_PCT(100), LV_PCT(100));
    lv_obj_clear_flag(V.root, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_bg_color(V.root, lv_color_hex(0x020816), 0);
    lv_obj_set_style_bg_grad_color(V.root, lv_color_hex(0x071c4b), 0);
    lv_obj_set_style_bg_grad_dir(V.root, LV_GRAD_DIR_VER, 0);
    lv_obj_set_style_bg_opa(V.root, LV_OPA_COVER, 0);

    V.sidebar = panel(V.root, 0, 0, 420, 1080, 0x040d22, 0);
    lv_obj_set_style_border_color(V.sidebar, lv_color_hex(0x123a82), 0);
    lv_obj_set_style_border_width(V.sidebar, 0, LV_PART_MAIN);
    lv_obj_set_style_border_side(V.sidebar, LV_BORDER_SIDE_RIGHT, 0);

    lv_obj_t *mark = panel(V.sidebar, 66, 58, 100, 100, 0x0757da, 22);
    lv_obj_set_style_border_color(mark, lv_color_hex(0x19b8ff), 0);
    lv_obj_set_style_border_width(mark, 3, 0);
    label(mark, 0, 16, 100, "NP", FONT_HERO, 0xffffff);
    V.brand = label(V.sidebar, 190, 62, 210, "NOVAPLAY", FONT_TITLE, 0xffffff);
    V.brand_sub = label(V.sidebar, 190, 108, 220, "PS4 AUTOCONNECT", FONT_SMALL, 0x4dbaff);

    static const char *const nav_labels[NAV_COUNT] = {
        LV_SYMBOL_HOME "   Início",
        LV_SYMBOL_GPS "   Localizar Console",
        LV_SYMBOL_DOWNLOAD "   Importar Chiaki",
        LV_SYMBOL_WIFI "   Minha Conta PSN",
        LV_SYMBOL_SETTINGS "   Configurações",
        "?   Tutorial",
        "i" "   Sobre"
    };
    for (int i = 0; i < NAV_COUNT; i++) {
        V.nav[i] = panel(V.sidebar, 28, 238 + i * 102, 360, 82, 0x0a1734, 18);
        label(V.nav[i], 28, 20, 320, nav_labels[i], FONT_HEADING, 0xe8f1ff);
    }

    V.main_title = label(V.root, 490, 62, 1020, "PS4 AutoConnect", FONT_HERO, 0xf4f8ff);
    V.subtitle = label(V.root, 496, 126, 1130,
        "Conecte-se ao seu PlayStation de forma rápida e automática.", FONT_BODY, 0xa7c3ef);

    V.card = panel(V.root, 490, 220, 1370, 490, 0x071a3b, 28);
    lv_obj_set_style_border_color(V.card, lv_color_hex(0x1458be), 0);
    lv_obj_set_style_border_width(V.card, 2, 0);
    lv_obj_set_style_bg_grad_color(V.card, lv_color_hex(0x0a2b68), 0);
    lv_obj_set_style_bg_grad_dir(V.card, LV_GRAD_DIR_HOR, 0);

    V.console_name = label(V.card, 500, 72, 760, "Seu PlayStation", FONT_HERO, 0xffffff);
    V.features = label(V.card, 520, 178, 760,
        LV_SYMBOL_OK "  Conexão automática\n"
        LV_SYMBOL_OK "  Interface em português\n"
        LV_SYMBOL_OK "  Configurações avançadas\n"
        LV_SYMBOL_OK "  Suporte a Chiaki Settings\n"
        LV_SYMBOL_OK "  Controle DualShock 4",
        FONT_BODY, 0xd3e4ff);
    lv_label_set_long_mode(V.features, LV_LABEL_LONG_WRAP);
    lv_obj_set_height(V.features, 240);

    V.connect = panel(V.root, 825, 752, 650, 112, 0x075ce5, 26);
    lv_obj_set_style_border_color(V.connect, lv_color_hex(0x20c4ff), 0);
    lv_obj_set_style_border_width(V.connect, 3, 0);
    lv_obj_set_style_shadow_color(V.connect, lv_color_hex(0x087cff), 0);
    lv_obj_set_style_shadow_width(V.connect, 32, 0);
    lv_obj_set_style_shadow_opa(V.connect, LV_OPA_70, 0);
    V.connect_label = label(V.connect, 0, 32, 650, LV_SYMBOL_PLAY "   Conectar ao PS4", FONT_HERO, 0xffffff);

    V.status_box = panel(V.root, 34, 910, 1360, 94, 0x03112a, 20);
    lv_obj_set_style_border_color(V.status_box, lv_color_hex(0x15458b), 0);
    lv_obj_set_style_border_width(V.status_box, 2, 0);
    V.status_dot = panel(V.status_box, 28, 32, 28, 28, COL_WARN, LV_RADIUS_CIRCLE);
    V.status_title = label(V.status_box, 78, 12, 1200, "Verificando rede...", FONT_HEADING, 0xffffff);
    V.status_text = label(V.status_box, 78, 52, 1200, "A busca de consoles é feita pela rede local.", FONT_CAPTION, 0xa8c2e9);

    V.footer = panel(V.root, 1420, 910, 460, 94, 0x03112a, 20);
    lv_obj_set_style_border_color(V.footer, lv_color_hex(0x15458b), 0);
    lv_obj_set_style_border_width(V.footer, 2, 0);
    V.footer_text = label(V.footer, 24, 30, 415, LV_SYMBOL_WIFI "  Remote Play  •  NovaPlay", FONT_HEADING, 0x3fa7ff);

    nav_paint();
    console_refresh();
    V.timer = lv_timer_create(timer_refresh, 1500, NULL);
}

bool novaplay_home_active(void) { return V.root && V.active; }

void novaplay_home_show(bool visible) {
    if (!V.root) return;
    V.active = visible;
    if (visible) {
        lv_obj_clear_flag(V.root, LV_OBJ_FLAG_HIDDEN);
        lv_obj_move_foreground(V.root);
        console_refresh();
    } else {
        lv_obj_add_flag(V.root, LV_OBJ_FLAG_HIDDEN);
    }
}

void novaplay_home_refresh(void) {
    if (V.root && V.active && !V.detail_open) console_refresh();
}

void novaplay_home_key(uint32_t key) {
    if (!V.root || !V.active) return;
    if (V.detail_open) {
        if (key == LV_KEY_ENTER || key == LV_KEY_ESC || key == LV_KEY_LEFT) {
            if (V.detail) { lv_obj_del(V.detail); V.detail = NULL; }
            V.detail_open = false;
            return;
        }
        return;
    }
    if (key == LV_KEY_UP) {
        V.focus = V.focus == NAV_COUNT ? NAV_HOME : (V.focus + NAV_COUNT - 1) % NAV_COUNT;
        nav_paint();
    } else if (key == LV_KEY_DOWN) {
        V.focus = V.focus == NAV_COUNT ? NAV_HOME : (V.focus + 1) % NAV_COUNT;
        nav_paint();
    } else if (key == LV_KEY_RIGHT) {
        V.focus = NAV_COUNT;
        nav_paint();
    } else if (key == LV_KEY_LEFT && V.focus == NAV_COUNT) {
        V.focus = NAV_HOME;
        nav_paint();
    } else if (key == LV_KEY_ENTER) {
        if (V.focus == NAV_COUNT) connect_selected();
        else activate();
    } else if (key == LV_KEY_ESC) {
        /* The dashboard is the top level; keep it on screen. */
    }
}

bool novaplay_home_back(void) {
    if (!novaplay_home_active()) return false;
    if (app_conn_state() == CONN_CONNECTING) { app_disconnect(); return true; }
    if (V.detail_open) {
        if (V.detail) { lv_obj_del(V.detail); V.detail = NULL; }
        V.detail_open = false;
    }
    return true;
}

