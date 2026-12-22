from pathlib import Path

p = Path("chiaki-lg/src/main.c")
s = p.read_text(encoding="utf-8")

replacements = [
    ('#define APP_DIR     "/media/developer/apps/usr/palm/applications/org.homebrew.chiaki"',
     '#define APP_DIR     "/media/developer/apps/usr/palm/applications/br.com.ps4autoconnect"'),
    ('"/media/developer/apps/usr/palm/applications/org.homebrew.chiaki/cacert.pem"',
     '"/media/developer/apps/usr/palm/applications/br.com.ps4autoconnect/cacert.pem"'),
    ('    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 0L);\n    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYHOST, 0L);',
     '    /* Never disable certificate validation for PSN credentials or API traffic. */\n    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 1L);\n    curl_easy_setopt(curl, CURLOPT_SSL_VERIFYHOST, 2L);'),
    ('        app_log("[APP] PIN requested — register first using chiaki-ng on PC\\n");\n        chiaki_session_set_login_pin(&g_session,\n            (const uint8_t *)"0000", 4);',
     '        app_log_always("[APP] Console requested registration PIN. Complete the official PS Remote Play registration first; no PIN is fabricated.\\n");'),
    ('app_log("[APP] Connected to PS5\\n");',
     'app_log("[APP] Connected to console\\n");')
]
for old, new in replacements:
    if old not in s:
        if new in s:
            continue
        raise SystemExit("Expected source fragment not found; refusing partial patch: " + old[:90])
    s = s.replace(old, new, 1)

p.write_text(s, encoding="utf-8")
print("Patched standalone app paths, strict TLS verification, and removed fake PIN submission.")
