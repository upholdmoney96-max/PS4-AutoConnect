#!/usr/bin/env python3
"""Polish PlayStation's native webOS presentation and finish Portuguese UI copy.

This runs after the product, audio, performance and diagnostics patches. It deliberately
leaves Chiaki's transport, authentication, LAN discovery, media decoder and feeder untouched.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys


def replace_once(path: Path, before: str, after: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(
            f"{path}: expected exactly one professional-UI anchor, found {count}: {before[:100]!r}"
        )
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def set_color_token(theme: Path, token: str, value: str) -> None:
    source = theme.read_text(encoding="utf-8")
    pattern = re.compile(rf"^(#define\s+{re.escape(token)}\s+)0x[0-9a-fA-F]+", re.MULTILINE)
    updated, count = pattern.subn(rf"\g<1>{value}", source)
    if count != 1:
        raise RuntimeError(f"{theme}: expected one color token {token}, found {count}")
    theme.write_text(updated, encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-professional-ui.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # A restrained midnight-blue palette: higher text contrast, clearer status colours,
    # and one consistent PlayStation-blue accent across Home, Settings and overlays.
    palette = {
        "COL_BG_TOP": "0x0a1933",
        "COL_BG_BOTTOM": "0x050912",
        "COL_INSET": "0x0a1428",
        "COL_TRACK": "0x1b2d4a",
        "COL_LINE": "0x29415f",
        "COL_ACCENT": "0x1677ff",
        "COL_ACCENT_HI": "0x60b5ff",
        "COL_ACCENT_DEEP": "0x0750a8",
        "COL_TEXT": "0xf4f7fc",
        "COL_MUTED": "0xa5b1c7",
        "COL_DIM": "0x72809b",
        "COL_OK": "0x42d392",
        "COL_WARN": "0xffc15b",
        "COL_ERR": "0xff667f",
        "COL_INFO": "0x66c8ff",
        "COL_DANGER_TEXT": "0xff9ba8",
        "COL_PS_CROSS": "0xb4caff",
        "COL_PS_CIRCLE": "0xffa0ab",
        "COL_PS_TRIANGLE": "0x63d9c5",
        "COL_PS_SQUARE": "0xe8a1df",
        "COL_ON_FROST": "0x09162a",
        "COL_SUBTLE": "0xc0cbe0",
        "COL_PSN": "0x2d79e8",
        "COL_PSN_DEEP": "0x1455a1",
        "COL_PSN_HI": "0x73c5ff",
        "COL_TINT_LAN": "0x174b99",
        "COL_TINT_PSN": "0x1d3c7a",
        "COL_TINT_NEUTRAL": "0x1a2c4a",
    }
    theme = root / "src/ui/theme.h"
    for token, value in palette.items():
        set_color_token(theme, token, value)

    # Put a compact PlayStation identity in the Home header and move the tabs
    # beside it. The mark is the same crisp vector glyph used by the app icon.
    home = root / "src/ui/home.c"
    replace_once(
        home,
        """    lv_obj_t *tabs = ctl_row(g.root, SP_S);
    lv_obj_set_pos(tabs, HOME_SAFE_X - 26, HOME_SAFE_Y - 8);
""",
        """    lv_obj_t *brand_plate = lv_obj_create(g.root);
    lv_obj_remove_style_all(brand_plate);
    lv_obj_set_size(brand_plate, 276, 66);
    lv_obj_set_style_bg_color(brand_plate, C(COL_SHEET), 0);
    lv_obj_set_style_bg_opa(brand_plate, LV_OPA_50, 0);
    lv_obj_set_style_border_width(brand_plate, 1, 0);
    lv_obj_set_style_border_color(brand_plate, C(COL_LINE), 0);
    lv_obj_set_style_border_opa(brand_plate, LV_OPA_70, 0);
    lv_obj_set_style_radius(brand_plate, 22, 0);
    lv_obj_set_style_pad_all(brand_plate, 0, 0);
    lv_obj_set_pos(brand_plate, HOME_SAFE_X - 12, HOME_SAFE_Y - 12);
    lv_obj_t *brand_mark = ui_logo(g.root, 48);
    lv_obj_set_pos(brand_mark, HOME_SAFE_X, HOME_SAFE_Y - 3);
    lv_obj_t *brand_name = ctl_label(g.root, FONT_HEADING, COL_TEXT, "PS");
    lv_obj_set_pos(brand_name, HOME_SAFE_X + 62, HOME_SAFE_Y - 1);
    lv_obj_t *brand_sub = ctl_label(g.root, FONT_SMALL, COL_ACCENT_HI, "PLAYSTATION REMOTE");
    lv_obj_set_style_text_letter_space(brand_sub, 2, 0);
    lv_obj_set_pos(brand_sub, HOME_SAFE_X + 64, HOME_SAFE_Y + 34);
    lv_obj_t *tabs = ctl_row(g.root, SP_S);
    lv_obj_set_pos(tabs, HOME_SAFE_X + 320, HOME_SAFE_Y - 8);
""",
    )
    replace_once(
        home,
        """        lv_obj_set_style_radius(g.tabs[s], LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(g.tabs[s], lv_color_white(), 0);
""",
        """        lv_obj_set_style_radius(g.tabs[s], LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_border_width(g.tabs[s], 1, 0);
        lv_obj_set_style_border_color(g.tabs[s], C(COL_ACCENT_HI), 0);
        lv_obj_set_style_border_opa(g.tabs[s], LV_OPA_TRANSP, 0);
        lv_obj_set_style_bg_color(g.tabs[s], lv_color_white(), 0);
""",
    )
    replace_once(
        home,
        """        motion_to(g.tabs[s], MO_BG_OPA, foc ? LV_OPA_COVER : LV_OPA_TRANSP, 180, 0, NULL);
        motion_color(g.tabs[s], LV_STYLE_TEXT_COLOR, foc ? COL_ON_FROST : act ? COL_TEXT : COL_DIM, 180);
""",
        """        motion_to(g.tabs[s], MO_BG_OPA, foc ? LV_OPA_COVER : act ? LV_OPA_20 : LV_OPA_TRANSP, 180, 0, NULL);
        motion_color(g.tabs[s], LV_STYLE_TEXT_COLOR, foc ? COL_ON_FROST : act ? COL_ACCENT_HI : COL_DIM, 180);
        motion_to(g.tabs[s], MO_BORDER_OPA, foc ? LV_OPA_COVER : act ? LV_OPA_50 : LV_OPA_TRANSP, 180, 0, NULL);
""",
    )
    replace_once(
        home,
        """    lv_obj_t *right = ctl_row(g.root, SP_XL);
    lv_obj_align(right, LV_ALIGN_TOP_RIGHT, -HOME_SAFE_X, HOME_SAFE_Y - 4);
""",
        """    lv_obj_t *right = ctl_row(g.root, SP_XL);
    lv_obj_set_style_bg_color(right, C(COL_SHEET), 0);
    lv_obj_set_style_bg_opa(right, LV_OPA_40, 0);
    lv_obj_set_style_border_width(right, 1, 0);
    lv_obj_set_style_border_color(right, C(COL_LINE), 0);
    lv_obj_set_style_border_opa(right, LV_OPA_70, 0);
    lv_obj_set_style_radius(right, LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_pad_hor(right, SP_XL, 0);
    lv_obj_set_style_pad_ver(right, SP_S, 0);
    lv_obj_align(right, LV_ALIGN_TOP_RIGHT, -HOME_SAFE_X, HOME_SAFE_Y - 4);
""",
    )

    # The audio patch already localizes the controls and presets after the
    # general product-copy patch. Assert that those Portuguese strings remain
    # present; do not patch them a second time or alter the neutral audio defaults.
    settings = root / "src/ui/home_settings.c"
    replace_once(
        settings,
        "Stereo PCM 48 kHz. Master volume is controlled by the TV.",
        "PCM estéreo 48 kHz. O volume principal é controlado pela TV.",
    )
    audio_source = settings.read_text(encoding="utf-8")
    for expected in [
        '"Perfil de som"', '"Graves"', '"Agudos"', '"Volume do aplicativo"',
        '"ÁUDIO NATIVO DA TV"', '"Estéreo 48 kHz"', '"Jogo"', '"Cinema"', '"Voz"',
        '"Personalizado"', 'PCM estéreo 48 kHz',
    ]:
        if expected not in audio_source:
            raise RuntimeError(f"Expected localized audio UI text is missing: {expected}")

    # Make the smoothing description technically accurate and translate the
    # remaining diagnostics/build details that were added after localization.
    smooth_old = 'row_seg(add_row(SET_STREAM, "Suavização", "Reduz travamentos do Wi-Fi com pequeno atraso"),'
    smooth_new = 'row_seg(add_row(SET_STREAM, "Suavização", "Amortece oscilações da rede, com possível atraso extra"),'
    source = settings.read_text(encoding="utf-8")
    if smooth_old in source:
        replace_once(settings, smooth_old, smooth_new)
    replace_once(
        settings,
        '"Diagnóstico", "Logs input, discovery and frame timing to /tmp/hotaru.log"',
        '"Diagnóstico", "Registra controles, descoberta e cadência em /tmp/play.log"',
    )
    replace_once(
        settings,
        '"LVGL %d.%d.%d, SDL2, libchiaki from chiaki-ng"',
        '"LVGL %d.%d.%d, SDL2 e libchiaki (chiaki-ng)"',
    )

    # Lightweight rendering profile for webOS TVs: Home focus/colour transitions are
    # applied immediately instead of scheduling many per-object LVGL animations.
    # The streaming thread and NDL decoder are not touched. Keep motion_then() for
    # the rare chained hide callback, but remove the repeated animation workload.
    motion = root / "src/ui/motion.c"
    replace_once(
        motion,
        """void motion_from(lv_obj_t *o, motion_prop_t p, int32_t from, int32_t to, uint32_t ms, uint32_t delay,
                 lv_anim_path_cb_t path) {
    if (!ms && !delay) {
        motion_set(o, p, to);
        return;
    }
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, o);
    lv_anim_set_exec_cb(&a, g_exec[p]);
    lv_anim_set_values(&a, from, to);
    lv_anim_set_time(&a, ms ? ms : 1);
    lv_anim_set_delay(&a, delay);
    lv_anim_set_path_cb(&a, path ? path : lv_anim_path_ease_out);
    lv_anim_start(&a);
}""",
        """void motion_from(lv_obj_t *o, motion_prop_t p, int32_t from, int32_t to, uint32_t ms, uint32_t delay,
                 lv_anim_path_cb_t path) {
    (void)from; (void)ms; (void)delay; (void)path;
    motion_set(o, p, to);
}""",
    )
    replace_once(
        motion,
        """void motion_color(lv_obj_t *o, lv_style_prop_t prop, uint32_t to, uint32_t ms) {
    lv_anim_exec_xcb_t ex =""",
        """void motion_color(lv_obj_t *o, lv_style_prop_t prop, uint32_t to, uint32_t ms) {
    ms = 0; /* update colour once; avoid per-frame style interpolation on the TV CPU */
    lv_anim_exec_xcb_t ex =""",
    )
    # The notice's large soft shadow triggers an expensive blur in LVGL software rendering.
    replace_once(home, "    lv_obj_set_style_shadow_width(g.notice, 50, 0);",
                 "    lv_obj_set_style_shadow_width(g.notice, 0, 0);")
    replace_once(home, "    lv_obj_set_style_shadow_opa(g.notice, LV_OPA_40, 0);",
                 "    lv_obj_set_style_shadow_opa(g.notice, LV_OPA_TRANSP, 0);")

    # Versioned assertions prevent a partial patch or an accidental UI rollback.
    home_source = home.read_text(encoding="utf-8")
    settings_source = settings.read_text(encoding="utf-8")
    theme_source = theme.read_text(encoding="utf-8")
    splash_source = (root / "src/ui/splash.c").read_text(encoding="utf-8")
    assert "ui_logo(g.root, 48)" in home_source and '"PS"' in home_source
    assert "HOME_SAFE_X + 320" in home_source and "MO_BORDER_OPA" in home_source
    motion_source = motion.read_text(encoding="utf-8")
    assert "motion_set(o, p, to);" in motion_source and "(void)delay;" in motion_source
    assert "ms = 0; /* update colour once" in motion_source
    assert "lv_obj_set_style_shadow_width(g.notice, 0, 0);" in home_source
    assert "LV_OPA_40" in home_source and "PLAYSTATION REMOTE" in home_source
    assert '"Perfil de som"' in settings_source and '"Jogo"' in settings_source
    assert "ÁUDIO NATIVO DA TV" in settings_source and "PCM estéreo 48 kHz" in settings_source
    assert "Registra controles, descoberta e cadência" in settings_source
    assert re.search(r"^#define\s+COL_ACCENT\s+0x1677ff\b", theme_source, re.MULTILINE)
    assert re.search(r"^#define\s+COL_TEXT\s+0xf4f7fc\b", theme_source, re.MULTILINE)
    assert '"PS Remote Play para PS4 e PS5"' in splash_source
    print("PlayStation professional UI: branded Home header, selected-tab states, status capsule, refined palette and complete Portuguese audio panel.")


if __name__ == "__main__":
    main()
