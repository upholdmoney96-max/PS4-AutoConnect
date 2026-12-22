#ifndef NOVAPLAY_IMPORT_SERVER_H
#define NOVAPLAY_IMPORT_SERVER_H

#include <stdbool.h>
#include <stddef.h>

/* Local-only, token-protected HTTP receiver for Chiaki settings exported on a phone. */
bool novaplay_import_server_start(void);
void novaplay_import_server_stop(void);
bool novaplay_import_server_take(char *path, size_t path_size);
bool novaplay_import_server_running(void);
const char *novaplay_import_server_token(void);

#endif
