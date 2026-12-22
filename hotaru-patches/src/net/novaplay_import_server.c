#include "novaplay_import_server.h"

#include <SDL.h>
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define IMPORT_PORT 8765
#define IMPORT_MAX_BODY (1024u * 1024u)
#define IMPORT_HEADER_MAX 8192
#define IMPORT_FILE "/tmp/novaplay-chiaki-settings.json"

static SDL_Thread *g_thread;
static SDL_atomic_t g_running;
static SDL_atomic_t g_ready;
static int g_listen_fd = -1;
static char g_token[33];

static void token_make(void) {
    unsigned char bytes[16] = { 0 };
    int fd = open("/dev/urandom", O_RDONLY);
    ssize_t n = fd >= 0 ? read(fd, bytes, sizeof(bytes)) : -1;
    if (fd >= 0) close(fd);
    if (n != (ssize_t)sizeof(bytes)) {
        uint32_t seed = (uint32_t)SDL_GetTicks() ^ (uint32_t)getpid() ^ (uint32_t)(uintptr_t)&g_token;
        for (size_t i = 0; i < sizeof(bytes); i++) {
            seed = seed * 1664525u + 1013904223u;
            bytes[i] = (unsigned char)(seed >> 24);
        }
    }
    for (size_t i = 0; i < sizeof(bytes); i++) snprintf(g_token + i * 2, 3, "%02x", bytes[i]);
    g_token[32] = '\0';
}

const char *novaplay_import_server_token(void) { return g_token; }

static bool send_all(int fd, const char *data, size_t len) {
    size_t sent = 0;
    while (sent < len) {
        ssize_t n = send(fd, data + sent, len - sent, 0);
        if (n <= 0) return false;
        sent += (size_t)n;
    }
    return true;
}

static void response(int fd, int status, const char *reason, const char *type, const char *body) {
    char head[512];
    size_t len = strlen(body);
    int n = snprintf(head, sizeof(head),
                     "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
                     "Cache-Control: no-store\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n\r\n",
                     status, reason, type, len);
    if (n > 0 && (size_t)n < sizeof(head)) {
        send_all(fd, head, (size_t)n);
        send_all(fd, body, len);
    }
}

static void serve_get(int fd) {
    char html[4096];
    int n = snprintf(html, sizeof(html),
        "<!doctype html><html lang='pt-br'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta charset='utf-8'><title>NovaPlay • Importar Chiaki</title>"
        "<style>body{margin:0;background:#061329;color:#edf5ff;font:18px system-ui;padding:24px}"
        "main{max-width:620px;margin:8vh auto;background:#0c2450;border:1px solid #187cff;border-radius:24px;"
        "padding:28px;box-shadow:0 0 40px #075ce555}h1{font-size:28px}p{color:#bcd3f6;line-height:1.5}"
        "input,button{box-sizing:border-box;width:100%%;padding:16px;margin:12px 0;border-radius:12px;font-size:17px}"
        "input{background:#081a35;color:white;border:1px solid #3665a5}button{border:0;background:#0864ef;"
        "color:white;font-weight:700}#msg{min-height:30px}</style><main><h1>NovaPlay — Importar Chiaki Settings</h1>"
        "<p>Selecione no celular o arquivo <b>chiaki-settings.json</b> exportado pelo seu aplicativo Android.</p>"
        "<input id='file' type='file' accept='.json,application/json'><button id='send'>Enviar para a TV</button>"
        "<p id='msg'>O arquivo será enviado diretamente pela rede local.</p></main>"
        "<script>document.getElementById('send').onclick=async()=>{const f=document.getElementById('file').files[0];"
        "const m=document.getElementById('msg');if(!f){m.textContent='Escolha o arquivo JSON primeiro.';return;}"
        "m.textContent='Enviando…';try{const r=await fetch(location.pathname.replace(/\\/$/,'')+'/upload',"
        "{method:'POST',headers:{'Content-Type':'application/json'},body:f});"
        "m.textContent=r.ok?await r.text():'Falha: '+await r.text();}catch(e){m.textContent='Erro de rede: '+e;}};</script></html>");
    if (n < 0 || (size_t)n >= sizeof(html)) {
        response(fd, 500, "Internal Server Error", "text/plain; charset=utf-8", "Não foi possível abrir a página.");
        return;
    }
    response(fd, 200, "OK", "text/html; charset=utf-8", html);
}

static bool read_headers(int fd, char *header, size_t cap, size_t *used) {
    *used = 0;
    while (*used + 1 < cap) {
        ssize_t n = recv(fd, header + *used, 1, 0);
        if (n <= 0) return false;
        (*used)++;
        if (*used >= 4 && memcmp(header + *used - 4, "\r\n\r\n", 4) == 0) {
            header[*used - 4] = '\0';
            return true;
        }
    }
    return false;
}

static size_t content_length(char *headers) {
    char *save = NULL;
    for (char *line = strtok_r(headers, "\r\n", &save); line; line = strtok_r(NULL, "\r\n", &save)) {
        if (!strncasecmp(line, "Content-Length:", 15)) {
            char *p = line + 15;
            while (*p == ' ' || *p == '\t') p++;
            char *end = NULL;
            unsigned long long n = strtoull(p, &end, 10);
            if (end == p || (*end && *end != '\r') || n > IMPORT_MAX_BODY) return 0;
            return (size_t)n;
        }
    }
    return 0;
}

static void serve_upload(int fd) {
    response(fd, 405, "Method Not Allowed", "text/plain; charset=utf-8", "Use POST para enviar o arquivo.");
}

static void handle_client(int fd) {
    char headers[IMPORT_HEADER_MAX];
    size_t used = 0;
    if (!read_headers(fd, headers, sizeof(headers), &used)) {
        response(fd, 400, "Bad Request", "text/plain; charset=utf-8", "Cabeçalho HTTP inválido.");
        return;
    }
    char method[8] = { 0 }, path[256] = { 0 };
    if (sscanf(headers, "%7s %255s", method, path) != 2) {
        response(fd, 400, "Bad Request", "text/plain; charset=utf-8", "Requisição inválida.");
        return;
    }
    char expected[96], upload[112];
    snprintf(expected, sizeof(expected), "/%s", g_token);
    snprintf(upload, sizeof(upload), "/%s/upload", g_token);
    if (!strcmp(method, "GET") && (!strcmp(path, expected) || !strcmp(path, "/"))) {
        if (strcmp(path, expected) != 0) {
            response(fd, 403, "Forbidden", "text/plain; charset=utf-8", "Use o endereço completo exibido na TV.");
            return;
        }
        serve_get(fd);
        return;
    }
    if (strcmp(method, "POST") || strcmp(path, upload)) {
        serve_upload(fd);
        return;
    }
    char *headers_copy = strdup(headers);
    if (!headers_copy) {
        response(fd, 500, "Internal Server Error", "text/plain; charset=utf-8", "Memória insuficiente.");
        return;
    }
    size_t len = content_length(headers_copy);
    free(headers_copy);
    if (len == 0 || len > IMPORT_MAX_BODY) {
        response(fd, 413, "Payload Too Large", "text/plain; charset=utf-8", "Arquivo vazio ou maior que 1 MB.");
        return;
    }
    FILE *out = fopen(IMPORT_FILE ".part", "wb");
    if (!out) {
        response(fd, 500, "Internal Server Error", "text/plain; charset=utf-8", "Não foi possível gravar o arquivo.");
        return;
    }
    size_t got = 0;
    char buf[8192];
    bool ok = true;
    while (got < len) {
        size_t want = len - got < sizeof(buf) ? len - got : sizeof(buf);
        ssize_t n = recv(fd, buf, want, 0);
        if (n <= 0 || fwrite(buf, 1, (size_t)n, out) != (size_t)n) {
            ok = false;
            break;
        }
        got += (size_t)n;
    }
    if (fclose(out) != 0) ok = false;
    if (!ok || got != len || rename(IMPORT_FILE ".part", IMPORT_FILE) != 0) {
        unlink(IMPORT_FILE ".part");
        response(fd, 400, "Bad Request", "text/plain; charset=utf-8", "Upload incompleto. Tente novamente.");
        return;
    }
    SDL_AtomicSet(&g_ready, 1);
    response(fd, 200, "OK", "text/plain; charset=utf-8",
             "Arquivo recebido. Volte à TV: a NovaPlay está validando os consoles.");
}

static int SDLCALL server_thread(void *unused) {
    (void)unused;
    while (SDL_AtomicGet(&g_running)) {
        fd_set set;
        FD_ZERO(&set);
        FD_SET(g_listen_fd, &set);
        struct timeval tv = { .tv_sec = 1, .tv_usec = 0 };
        int ready = select(g_listen_fd + 1, &set, NULL, NULL, &tv);
        if (ready <= 0) continue;
        int client = accept(g_listen_fd, NULL, NULL);
        if (client < 0) {
            if (errno == EINTR) continue;
            if (!SDL_AtomicGet(&g_running)) break;
            continue;
        }
        struct timeval timeout = { .tv_sec = 8, .tv_usec = 0 };
        setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        setsockopt(client, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
        handle_client(client);
        shutdown(client, SHUT_RDWR);
        close(client);
    }
    return 0;
}

bool novaplay_import_server_start(void) {
    if (g_thread) return true;
    token_make();
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return false;
    int yes = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(IMPORT_PORT);
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(fd, 2) != 0) {
        close(fd);
        return false;
    }
    g_listen_fd = fd;
    SDL_AtomicSet(&g_running, 1);
    SDL_AtomicSet(&g_ready, 0);
    g_thread = SDL_CreateThread(server_thread, "novaplay-import", NULL);
    if (!g_thread) {
        SDL_AtomicSet(&g_running, 0);
        close(g_listen_fd);
        g_listen_fd = -1;
        return false;
    }
    return true;
}

void novaplay_import_server_stop(void) {
    SDL_AtomicSet(&g_running, 0);
    if (g_listen_fd >= 0) {
        shutdown(g_listen_fd, SHUT_RDWR);
        close(g_listen_fd);
        g_listen_fd = -1;
    }
    if (g_thread) {
        SDL_WaitThread(g_thread, NULL);
        g_thread = NULL;
    }
    unlink(IMPORT_FILE ".part");
}

bool novaplay_import_server_take(char *path, size_t path_size) {
    if (!path || path_size == 0 || !SDL_AtomicGet(&g_ready)) return false;
    SDL_AtomicSet(&g_ready, 0);
    snprintf(path, path_size, "%s", IMPORT_FILE);
    return true;
}

bool novaplay_import_server_running(void) { return g_thread != NULL && SDL_AtomicGet(&g_running); }
