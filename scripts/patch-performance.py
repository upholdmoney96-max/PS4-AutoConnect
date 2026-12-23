#!/usr/bin/env python3
"""Reduce LVGL work during Home focus changes and keep tile scaling out of layout."""
from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: expected exactly one optimization anchor, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-performance.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()

    # Animate transform size rather than layout width and height independently.
    replace_once(
        root / "src/ui/home.c",
        "        motion_to(t->tile, MO_W, s, ms, 0, NULL);\n"
        "        motion_to(t->tile, MO_H, s, ms, 0, NULL);",
        "        motion_to(t->tile, MO_GROW, s - TILE_S, ms, 0, motion_spring);",
    )

    # Only the previously focused row and the new row need animation.
    # This avoids sweeping all settings rows on every D-pad press.
    settings = root / "src/ui/home_settings.c"
    old_focus = """void home_settings_focus(int panel, int row) {
    for (int p = 0; p < SET__N; p++) {
        if (p == SET_LOG) {
            bool on = p == panel && row >= 0;
            motion_to(g.log_card, MO_OUTLINE_OPA, on ? LV_OPA_COVER : LV_OPA_TRANSP, 160, 0, NULL);
            continue;
        }
        for (int i = 0; i < g.nrows[p]; i++) {
            prow_t *r = &g.rows[p][i];
            bool on = p == panel && i == row;
            motion_to(r->row, MO_OUTLINE_OPA, on ? LV_OPA_COVER : LV_OPA_TRANSP, 160, 0, NULL);
            motion_to(r->row, MO_BG_OPA, on ? LV_OPA_20 : 12, 160, 0, NULL);
            if (r->kind == ROW_SEG) ctl_seg_focus(&r->seg, on);
            if (r->kind == ROW_METER) ctl_meter_focus(&r->meter, on);
        }
    }
    if (panel == SET_ACCOUNT) {
        A.focus = row;
        account_summary_refresh();
    }
}"""
    new_focus = """static void play_focus_row(int panel, int row, bool on) {
    if (panel < 0 || panel >= SET__N || row < 0 || row >= g.nrows[panel]) return;
    prow_t *r = &g.rows[panel][row];
    motion_to(r->row, MO_OUTLINE_OPA, on ? LV_OPA_COVER : LV_OPA_TRANSP, 160, 0, NULL);
    motion_to(r->row, MO_BG_OPA, on ? LV_OPA_20 : 12, 160, 0, NULL);
    if (r->kind == ROW_SEG) ctl_seg_focus(&r->seg, on);
    if (r->kind == ROW_METER) ctl_meter_focus(&r->meter, on);
}

void home_settings_focus(int panel, int row) {
    static int previous_panel = -1, previous_row = -1;
    if (panel == previous_panel && row == previous_row) return;

    if (previous_panel == SET_LOG)
        motion_to(g.log_card, MO_OUTLINE_OPA, LV_OPA_TRANSP, 160, 0, NULL);
    else
        play_focus_row(previous_panel, previous_row, false);

    if (panel == SET_LOG)
        motion_to(g.log_card, MO_OUTLINE_OPA, row >= 0 ? LV_OPA_COVER : LV_OPA_TRANSP, 160, 0, NULL);
    else
        play_focus_row(panel, row, true);

    previous_panel = panel;
    previous_row = row;
    if (panel == SET_ACCOUNT) {
        A.focus = row;
        account_summary_refresh();
    }
}"""
    replace_once(settings, old_focus, new_focus)

    check = settings.read_text(encoding="utf-8")
    focus = check.split("void home_settings_focus(int panel, int row) {", 1)[1].split("\n}", 1)[0]
    if "for (int p = 0; p < SET__N" in focus or "for (int i = 0; i < g.nrows" in focus:
        raise RuntimeError("Settings focus still sweeps whole panels")
    if "play_focus_row(previous_panel, previous_row, false)" not in focus or "play_focus_row(panel, row, true)" not in focus:
        raise RuntimeError("Previous/current row focus updates are missing")

    print("Play panel optimization: transform-only tile scaling and previous/current-row-only focus updates.")


if __name__ == "__main__":
    main()
