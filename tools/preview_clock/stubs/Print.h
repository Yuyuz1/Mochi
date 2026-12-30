#pragma once
#include "Arduino.h"
class Print {
 public:
  virtual size_t write(uint8_t c) = 0;
  size_t print(const char *s) {
    size_t n = 0;
    while (*s) n += write(static_cast<uint8_t>(*s++));
    return n;
  }
  size_t print(const String &s) { return print(s.c_str()); }
  size_t print(char c) { return write(c); }
  size_t print(int i) { return print(std::to_string(i)); }
};
