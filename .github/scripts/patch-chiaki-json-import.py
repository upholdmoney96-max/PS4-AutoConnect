from pathlib import Path
import json

appinfo = json.loads(Path("chiaki-lg/packaging/appinfo.json").read_text(encoding="utf-8"))
app_id = appinfo["id"]
base = Path("chiaki-lg/src")
cfile = base / "config_import.c"
hfile = base / "config_import.h"
uifile = base / "ui.c"

c = cfile.read_text(encoding="utf-8")
if "config_try_import_chiaki_json" not in c:
    c = c.replace('#include <ctype.h>', '#include <ctype.h>\n#include <json-c/json.h>')
    c += r'''

/* Import the native Chiaki settings JSON export (chiaki-settings.json).
 * This format already stores the registration keys as base64 strings.
 * The PSN account ID is not part of this export; it is preserved from the
 * current config when available and is not fabricated.
 */
ChiakiImportResult config_try_import_chiaki_json(
    const char *json_path,
    const char *config_path)
{
    char imported_path[512];
    snprintf(imported_path, sizeof(imported_path), "%s.imported", json_path);

    const char *actual_path = NULL;
    FILE *probe = fopen(json_path, "r");
    if (probe) {
        actual_path = json_path;
        fclose(probe);
    } else {
        probe = fopen(imported_path, "r");
        if (probe) {
            actual_path = imported_path;
            fclose(probe);
        } else {
            return CI_FILE_NOT_FOUND;
        }
    }

    struct json_object *root = json_object_from_file(actual_path);
    if (!root) {
        app_log_always("[IMPORT-JSON] Invalid JSON file\n");
        return CI_PARSE_ERROR;
    }

    struct json_object *settings = NULL, *hosts = NULL, *host = NULL;
    struct json_object *reg = NULL, *rp = NULL, *type = NULL, *mac = NULL;
    if (!json_object_object_get_ex(root, "settings", &settings) ||
        !json_object_object_get_ex(settings, "registered_hosts", &hosts) ||
        !json_object_is_type(hosts, json_type_array) ||
        json_object_array_length(hosts) < 1) {
        json_object_put(root);
        app_log_always("[IMPORT-JSON] registered_hosts is missing or empty\n");
        return CI_PARSE_ERROR;
    }

    host = json_object_array_get_idx(hosts, 0);
    if (!host ||
        !json_object_object_get_ex(host, "rp_regist_key", &reg) ||
        !json_object_object_get_ex(host, "rp_key", &rp) ||
        !json_object_object_get_ex(host, "rp_key_type", &type)) {
        json_object_put(root);
        app_log_always("[IMPORT-JSON] Required registration fields are missing\n");
        return CI_PARSE_ERROR;
    }

    const char *registered_key = json_object_get_string(reg);
    const char *rp_key = json_object_get_string(rp);
    int key_type = json_object_get_int(type);
    if (!registered_key || !*registered_key || !rp_key || !*rp_key ||
        key_type < 0 || key_type > 16) {
        json_object_put(root);
        app_log_always("[IMPORT-JSON] Registration values are invalid\n");
        return CI_PARSE_ERROR;
    }

    const char *server_mac = "";
    if (json_object_object_get_ex(host, "server_mac", &mac) &&
        json_object_is_type(mac, json_type_string)) {
        server_mac = json_object_get_string(mac);
        if (!server_mac) server_mac = "";
    }

    struct json_object *cfg = json_object_from_file(config_path);
    if (!cfg || !json_object_is_type(cfg, json_type_object)) {
        if (cfg) json_object_put(cfg);
        cfg = json_object_new_object();
    }

    /* Keep the IP, PSN account ID, video preferences and other user settings. */
    json_object_object_add(cfg, "ps5", json_object_new_boolean(0));
    json_object_object_add(cfg, "registered_key", json_object_new_string(registered_key));
    json_object_object_add(cfg, "rp_key", json_object_new_string(rp_key));
    json_object_object_add(cfg, "rp_key_type", json_object_new_int(key_type));
    json_object_object_add(cfg, "ps5_mac", json_object_new_string(server_mac));
    struct json_object *wakeup_existing = NULL;
    if (!json_object_object_get_ex(cfg, "wakeup", &wakeup_existing))
        json_object_object_add(cfg, "wakeup", json_object_new_boolean(1));

    struct json_object *account_id_obj = NULL;
    const char *account_id = NULL;
    bool has_account_id = json_object_object_get_ex(cfg, "psn_account_id", &account_id_obj) &&
        account_id_obj && json_object_is_type(account_id_obj, json_type_string) &&
        (account_id = json_object_get_string(account_id_obj)) && account_id[0];

    int write_result = json_object_to_file_ext(
        config_path, cfg, JSON_C_TO_STRING_PRETTY);
    json_object_put(cfg);
    json_object_put(root);
    if (write_result != 0) {
        app_log_always("[IMPORT-JSON] Could not write config.json\n");
        return CI_WRITE_ERROR;
    }

    if (actual_path == json_path) {
        if (rename(json_path, imported_path) == 0)
            app_log_always("[IMPORT-JSON] Imported and renamed source to .imported\n");
        else
            app_log_always("[IMPORT-JSON] Imported; source rename was not possible\n");
    }

    app_log_always("[IMPORT-JSON] PS4 registration imported. IP address remains unchanged.\n");
    return has_account_id ? CI_SUCCESS : CI_SUCCESS_NEEDS_ACCOUNT_ID;
}
'''
    cfile.write_text(c, encoding="utf-8")

h = hfile.read_text(encoding="utf-8")
if "config_try_import_chiaki_json" not in h:
    h = h.replace("    CI_WRITE_ERROR        = 4,  /* Could not write config.json */", "    CI_WRITE_ERROR        = 4,  /* Could not write config.json */" + chr(10) + "    CI_SUCCESS_NEEDS_ACCOUNT_ID = 5, /* Keys imported; PSN Account-ID is still required */")
    h += r'''

/* Import a native Chiaki chiaki-settings.json export into config.json. */
ChiakiImportResult config_try_import_chiaki_json(
    const char *json_path,
    const char *config_path);
'''
    hfile.write_text(h, encoding="utf-8")

ui = uifile.read_text(encoding="utf-8")
old = 'ChiakiImportResult res = config_try_import_chiaki_ini(ini_path, config_path);'
new = '''char json_path[512];
                        snprintf(json_path, sizeof(json_path),
                                 "/media/developer/apps/usr/palm/applications/__APP_ID__/chiaki-settings.json");
                        /* Prefer JSON: a bundled/default INI can exist and otherwise
                         * block the JSON fallback with an unrelated parse error. */
                        ChiakiImportResult res = config_try_import_chiaki_json(json_path, config_path);
                        if (res == CI_FILE_NOT_FOUND)
                            res = config_try_import_chiaki_ini(ini_path, config_path);'''.replace("__APP_ID__", app_id)
if "config_try_import_chiaki_json(json_path" not in ui:
    if old not in ui:
        raise SystemExit("Could not locate Import Config handler in ui.c")
    ui = ui.replace(old, new, 1)
    ui = ui.replace('chiaki-ng-Default.ini not found. Copy it to the TV first.',
                    'Chiaki settings JSON not found. Copy chiaki-settings.json to the TV first.')
    ui = ui.replace('Import failed: could not parse chiaki-ng INI.',
                    'Import failed: invalid Chiaki settings JSON or INI.')
    account_case = r"""                        case CI_SUCCESS_NEEDS_ACCOUNT_ID:
                            snprintf(msg, sizeof(msg), "Keys imported. PSN Account-ID is missing; connection needs it.");
                            ui_reload_cfg(cfg, config_path);
                            if (cfg && cfg->host && cfg->host[0])
                                snprintf(ip, sizeof(ip), "%s", cfg->host);
                            break;
"""
    if "case CI_SUCCESS_NEEDS_ACCOUNT_ID:" not in ui:
        ui = ui.replace("                        case CI_SUCCESS:\\n", account_case + "                        case CI_SUCCESS:\\n", 1)
    uifile.write_text(ui, encoding="utf-8")

print("Added native chiaki-settings.json importer and UI fallback.")
