// Clawd Mochi Plus / ESP32-C3 SuperMini / ST7789 240x240
// Based on yousifamanuel/clawd-mochi, MIT (see LICENSE).
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <SPI.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <NimBLEDevice.h>
#include <sys/time.h>
#include <esp_arduino_version.h>
#include "controller.h"
#include "device.h"
void setup() { deviceSetup(); }
void loop() { deviceLoop(); }
