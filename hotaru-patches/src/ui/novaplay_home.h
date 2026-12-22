#ifndef NOVAPLAY_HOME_H
#define NOVAPLAY_HOME_H

#include <stdbool.h>
#include <stdint.h>
#include <lvgl.h>

void novaplay_home_create(lv_obj_t *parent);
bool novaplay_home_active(void);
void novaplay_home_show(bool visible);
void novaplay_home_key(uint32_t key);
bool novaplay_home_back(void);
void novaplay_home_refresh(void);
void home_open_settings_panel(int panel);

#endif
