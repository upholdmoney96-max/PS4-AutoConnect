#!/usr/bin/env python3
"""Add post-patch host regressions for core persistence, feeder and 30/60 fps pacing."""
from pathlib import Path
import sys


def replace_once(path: Path, before: str, after: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(before)
    if count != 1:
        raise RuntimeError(f"{path}: expected one {label} anchor, found {count}: {before[:120]!r}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-source-regression-tests.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    harness = root / "tests/host/harness.c"

    # The product patch gives Play its own config namespace. Keep test data isolated
    # while pointing the patched client at that same temporary directory.
    replace_once(
        harness,
        'setenv("HOTARU_CONFIG_DIR", g_config_dir, 1); /* never the developer\'s own settings */',
        'setenv("NOVAPLAY_CONFIG_DIR", g_config_dir, 1); /* Play config stays inside the isolated test directory */',
        "Play config environment",
    )
    replace_once(
        harness,
        'bool v1_settings = argc > 1 && !strcmp(argv[1], "v1-settings");',
        'bool v1_settings = argc > 1 && !strcmp(argv[1], "v1-settings");\n'
        '    bool core_only = argc > 1 && !strcmp(argv[1], "core-only");',
        "core-only mode",
    )

    # Verify defaults and round-trip persistence of the new audio controls.
    replace_once(
        harness,
        '    expect(!config_load() && config_host_count() == 0 && config_psn_count() == 0,\n'
        '           "no config file: defaults, no consoles, no PSN account");',
        '    expect(!config_load() && config_host_count() == 0 && config_psn_count() == 0 &&\n'
        '               config_get()->stream.smooth_ms == 100 && config_get()->audio.bass_db == 0 &&\n'
        '               config_get()->audio.treble_db == 0 && config_get()->audio.volume_pct == 100,\n'
        '           "no config file: Play defaults, no consoles, no PSN account");',
        "default settings",
    )
    replace_once(
        harness,
        "    c->session.sleep_on_disconnect = true;\n",
        "    c->session.sleep_on_disconnect = true;\n"
        "    c->audio.bass_db = -2;\n"
        "    c->audio.treble_db = 4;\n"
        "    c->audio.volume_pct = 85;\n",
        "audio persistence setup",
    )
    replace_once(
        harness,
        '                !strcmp(p->access_token, "access=token") && !strcmp(p->refresh_token, "refresh-token") &&\n'
        '                !strcmp(config_device_uid(), duid),',
        '                !strcmp(p->access_token, "access=token") && !strcmp(p->refresh_token, "refresh-token") &&\n'
        '                c->audio.bass_db == -2 && c->audio.treble_db == 4 && c->audio.volume_pct == 85 &&\n'
        '                !strcmp(config_device_uid(), duid),',
        "audio persistence assertion",
    )

    # Exercise the same burst/recovery behavior at 30 fps as well as the existing
    # 60 fps case. This is test-only: it does not force the application to 30 fps.
    replace_once(
        harness,
        "    pacer_schedule(&p, prev + 400, T, 200); /* a stall longer than the delay */\n"
        '    expect(p.restarts == before + 1, "a stall longer than the delay restarts the cadence");\n',
        "    pacer_schedule(&p, prev + 400, T, 200); /* a stall longer than the delay */\n"
        '    expect(p.restarts == before + 1, "a stall longer than the delay restarts the cadence");\n'
        "\n"
        "    const double T30 = 1000.0 / 30.0;\n"
        "    pacer_t p30;\n"
        "    pacer_reset(&p30);\n"
        "    double prev30 = 0, worst30 = 0, best30 = 1e9;\n"
        "    unsigned settled_restarts30 = 0;\n"
        "    for (int i = 0; i < 30 * 60; i++) {\n"
        "        double sent = i * T30, arrival = sent;\n"
        "        double phase = sent - 500.0 * (int)(sent / 500.0);\n"
        "        if (phase < 115) arrival = sent - phase + 115;\n"
        "        double due = pacer_schedule(&p30, arrival, T30, 200);\n"
        "        if (i >= 30 * 40) {\n"
        "            double step = due - prev30;\n"
        "            if (step > worst30) worst30 = step;\n"
        "            if (step < best30) best30 = step;\n"
        "            if (i == 30 * 40) settled_restarts30 = p30.restarts;\n"
        "        }\n"
        "        prev30 = due;\n"
        "    }\n"
        '    expect(worst30 < T30 * 1.05 && best30 > T30 * 0.95 && p30.restarts == settled_restarts30,\n'
        '           "smoothing keeps a bursty 30 fps stream on an even cadence");\n'
        '    expect(p30.delay_ms > 115 && p30.delay_ms < 160,\n'
        '           "30 fps smoothing adapts its delay to the simulated network stall");\n',
        "30 fps pacing regression",
    )

    # Run only the platform-independent core suite after product patches. The full
    # UI suite remains on pristine upstream because its visual copy is localized.
    replace_once(
        harness,
        "        test_update_versions();\n"
        "        /* No demo consoles any more: seed three registered ones (not saved) so the Hosts list, the\n",
        "        test_update_versions();\n"
        "        if (core_only) {\n"
        '            printf("== %d core regression failure(s)\\n", g_fail);\n'
        "            return g_fail ? 1 : 0;\n"
        "        }\n"
        "        /* No demo consoles any more: seed three registered ones (not saved) so the Hosts list, the\n",
        "post-patch core test exit",
    )

    updated = harness.read_text(encoding="utf-8")
    for expected in [
        'strcmp(argv[1], "core-only")',
        'setenv("NOVAPLAY_CONFIG_DIR", g_config_dir, 1)',
        'c->audio.bass_db == -2',
        'smoothing keeps a bursty 30 fps stream on an even cadence',
    ]:
        assert expected in updated, f"Missing regression check: {expected}"
    print("Play post-patch core regression mode: config/audio persistence, feeder and 30/60 fps pacer.")


if __name__ == "__main__":
    main()
