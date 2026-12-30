#pragma once
// Host-only compatibility layer. Every drawing operation is performed by
// Adafruit_GFX itself; the ESP32 also uses memory-mapped PROGMEM.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <algorithm>
#include <string>
using String = std::string;
using std::min;
using std::max;
using std::abs;
class __FlashStringHelper;
#define PROGMEM
#define pgm_read_byte(addr) (*(const uint8_t *)(addr))
#define pgm_read_word(addr) (*(const uint16_t *)(addr))
#define pgm_read_dword(addr) (*(const uint32_t *)(addr))
#define PI 3.14159265358979323846
#define radians(v) ((v) * (PI / 180.0))
#define constrain(n, lo, hi) ((n)<(lo)?(lo):((n)>(hi)?(hi):(n)))
