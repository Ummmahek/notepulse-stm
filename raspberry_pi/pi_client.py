"""
NotePulse – Raspberry Pi Physical IoT Telemetry Client
======================================================
Connects to the NotePulse ML Brain running on your Laptop over WiFi/LAN
via WebSocket (ws://<laptop-ip>:8765).

Features:
1. Cyberpunk Real-Time Terminal HUD (Note, Hz, Cents, Waveform, Confidence)
2. Physical GPIO LED Feedback (Green = In-Tune, Blue = Flat, Red = Sharp)
3. Optional I2C 128x64 OLED Display Support (SSD1306)
4. Optional Physical Push Button for remote start/stop control
"""

import asyncio
import json
import logging
import os
import sys
import argparse
import math
import time

# Colored terminal output
try:
    from colorama import init, Fore, Back, Style
    init(autoreset=True)
    COLOR_ENABLED = True
except ImportError:
    COLOR_ENABLED = False
    class Fore:
        GREEN = RED = BLUE = CYAN = YELLOW = MAGENTA = WHITE = RESET = ""
    class Style:
        BRIGHT = DIM = RESET_ALL = ""

# ─────────────────────────────────────────────────────────────
# Optional Raspberry Pi GPIO Setup
# ─────────────────────────────────────────────────────────────
GPIO_AVAILABLE = False
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
except (ImportError, RuntimeError):
    try:
        from gpiozero import LED, Button
        GPIO_AVAILABLE = "gpiozero"
    except (ImportError, RuntimeError):
        GPIO_AVAILABLE = False

# Default Pin Definitions (BCM numbering)
PIN_LED_INTUNE = 17  # Green LED
PIN_LED_FLAT   = 27  # Blue LED
PIN_LED_SHARP  = 22  # Red LED
PIN_BUTTON     = 23  # Push Button (remote trigger)

# ─────────────────────────────────────────────────────────────
# Optional I2C OLED (SSD1306) Setup
# ─────────────────────────────────────────────────────────────
OLED_AVAILABLE = False
try:
    import board
    import busio
    from PIL import Image, ImageDraw, ImageFont
    import adafruit_ssd1306
    i2c = busio.I2C(board.SCL, board.SDA)
    oled = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)
    oled.fill(0)
    oled.show()
    OLED_AVAILABLE = True
except Exception:
    OLED_AVAILABLE = False


class PiHardwareManager:
    """Manages physical LEDs, Buttons, and OLED screen on Raspberry Pi."""

    def __init__(self, enable_gpio: bool = True, enable_oled: bool = True):
        self.enable_gpio = enable_gpio and (GPIO_AVAILABLE is not False)
        self.enable_oled = enable_oled and OLED_AVAILABLE
        self.in_tune_led = None
        self.flat_led = None
        self.sharp_led = None
        self.button = None

        if self.enable_gpio:
            try:
                if GPIO_AVAILABLE == "gpiozero":
                    from gpiozero import LED
                    self.in_tune_led = LED(PIN_LED_INTUNE)
                    self.flat_led = LED(PIN_LED_FLAT)
                    self.sharp_led = LED(PIN_LED_SHARP)
                else:
                    GPIO.setmode(GPIO.BCM)
                    GPIO.setwarnings(False)
                    GPIO.setup([PIN_LED_INTUNE, PIN_LED_FLAT, PIN_LED_SHARP], GPIO.OUT)
                    GPIO.output([PIN_LED_INTUNE, PIN_LED_FLAT, PIN_LED_SHARP], GPIO.LOW)
            except Exception as e:
                print(f"[GPIO Warning] Failed to initialize GPIO: {e}")
                self.enable_gpio = False

    def update_leds(self, status: str, tuning_status: str, cents_off: float):
        """Updates physical LEDs based on pitch tuning deviation."""
        if not self.enable_gpio:
            return

        is_silent = status in ("SILENCE", "LOW_CONFIDENCE", "ERROR")
        if is_silent:
            self._set_leds(in_tune=False, flat=False, sharp=False)
            return

        abs_cents = abs(cents_off)
        if abs_cents <= 10 or tuning_status in ("IN_TUNE", "PERFECT"):
            self._set_leds(in_tune=True, flat=False, sharp=False)
        elif cents_off < -10 or tuning_status == "FLAT":
            self._set_leds(in_tune=False, flat=True, sharp=False)
        elif cents_off > 10 or tuning_status == "SHARP":
            self._set_leds(in_tune=False, flat=False, sharp=True)

    def _set_leds(self, in_tune: bool, flat: bool, sharp: bool):
        if GPIO_AVAILABLE == "gpiozero":
            if self.in_tune_led: self.in_tune_led.value = 1 if in_tune else 0
            if self.flat_led: self.flat_led.value = 1 if flat else 0
            if self.sharp_led: self.sharp_led.value = 1 if sharp else 0
        else:
            GPIO.output(PIN_LED_INTUNE, GPIO.HIGH if in_tune else GPIO.LOW)
            GPIO.output(PIN_LED_FLAT, GPIO.HIGH if flat else GPIO.LOW)
            GPIO.output(PIN_LED_SHARP, GPIO.HIGH if sharp else GPIO.LOW)

    def update_oled(self, note: str, freq: float, cents: float, conf: float, status: str):
        """Renders real-time pitch statistics to 128x64 I2C OLED display."""
        if not self.enable_oled:
            return
        try:
            image = Image.new("1", (128, 64))
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 0, 127, 63), outline=1, fill=0)

            # Header
            draw.text((8, 4), "NOTEPULSE PI NODE", fill=1)
            draw.line((0, 15, 127, 15), fill=1)

            if status == "SILENCE":
                draw.text((25, 30), "-- LISTENING --", fill=1)
            else:
                # Main Note Display
                draw.text((10, 20), f"NOTE: {note}", fill=1)
                draw.text((10, 34), f"FREQ: {freq:.1f} Hz", fill=1)
                cents_str = f"+{cents:.1f}c" if cents >= 0 else f"{cents:.1f}c"
                draw.text((10, 48), f"DEV: {cents_str} | {int(conf*100)}%", fill=1)

            oled.image(image)
            oled.show()
        except Exception:
            pass

    def cleanup(self):
        if self.enable_gpio:
            self._set_leds(False, False, False)
            if GPIO_AVAILABLE != "gpiozero":
                GPIO.cleanup()
        if self.enable_oled:
            try:
                oled.fill(0)
                oled.show()
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────
# Real-Time Terminal HUD
# ─────────────────────────────────────────────────────────────
def render_terminal_hud(data: dict, laptop_ip: str):
    """Prints a cyberpunk terminal HUD."""
    note = data.get("note", "--")
    freq = data.get("frequency", 0.0)
    target_freq = data.get("target_freq", 0.0)
    cents_off = data.get("cents_off", 0.0)
    tuning_status = data.get("tuning_status", "UNKNOWN")
    conf = data.get("confidence", 0.0)
    latency = data.get("latency_ms", 0.0)
    status = data.get("status", "LIVE")

    # Color definitions
    if status == "SILENCE":
        note_color = Fore.WHITE
        badge = f"{Fore.YELLOW}[ SILENCE / LISTENING ]"
    elif abs(cents_off) <= 10 or tuning_status in ("IN_TUNE", "PERFECT"):
        note_color = Fore.GREEN
        badge = f"{Fore.GREEN}{Style.BRIGHT}[ IN TUNE (±10¢) ]"
    elif cents_off < -10:
        note_color = Fore.BLUE
        badge = f"{Fore.BLUE}{Style.BRIGHT}[ FLAT ({cents_off:+.1f}¢) ]"
    else:
        note_color = Fore.RED
        badge = f"{Fore.RED}{Style.BRIGHT}[ SHARP ({cents_off:+.1f}¢) ]"

    # Cents Bar Visualizer (-50c to +50c)
    bar_width = 30
    normalized_pos = int(((cents_off + 50) / 100) * bar_width)
    normalized_pos = max(0, min(bar_width - 1, normalized_pos))
    bar_chars = ["-"] * bar_width
    bar_chars[bar_width // 2] = "|"
    bar_chars[normalized_pos] = "▲"
    cents_bar = "".join(bar_chars)

    # Clear screen & redraw
    sys.stdout.write("\033[H")  # Move cursor to top-left
    print(f"{Fore.CYAN}{Style.BRIGHT}╔═══════════════════════════════════════════════════════════════════╗")
    print(f"{Fore.CYAN}{Style.BRIGHT}║             🎵 NOTEPULSE – RASPBERRY PI IOT NODE                  ║")
    print(f"{Fore.CYAN}{Style.BRIGHT}║    Connected to Laptop Brain: {Fore.WHITE}{laptop_ip:<16}{Fore.CYAN}{Style.BRIGHT} Latency: {latency:4.1f} ms  ║")
    print(f"{Fore.CYAN}{Style.BRIGHT}╠═══════════════════════════════════════════════════════════════════╣")
    print(f"║                                                                   ║")
    print(f"║   DETECTED NOTE:  {note_color}{Style.BRIGHT}{note:<6}{Style.RESET_ALL}        TUNING: {badge:<30}{Fore.CYAN}{Style.BRIGHT}  ║")
    print(f"║   FREQUENCY:      {Fore.WHITE}{freq:6.2f} Hz    TARGET: {target_freq:6.2f} Hz              {Fore.CYAN}{Style.BRIGHT}║")
    print(f"║   AI CONFIDENCE:  {Fore.MAGENTA}{conf*100:5.1f}%       DEV: {cents_off:+6.1f} cents              {Fore.CYAN}{Style.BRIGHT}║")
    print(f"║                                                                   ║")
    print(f"║   CENTS GAUGE:  FLAT [-50c] [{cents_bar}] [+50c] SHARP  ║")
    print(f"║                                                                   ║")
    print(f"║   HARDWARE:  GPIO LEDs: {'ACTIVE' if GPIO_AVAILABLE else 'OFF':<6}  OLED: {'ACTIVE' if OLED_AVAILABLE else 'OFF':<6}                  ║")
    print(f"{Fore.CYAN}{Style.BRIGHT}╚═══════════════════════════════════════════════════════════════════╝{Style.RESET_ALL}")
    sys.stdout.flush()


# ─────────────────────────────────────────────────────────────
# WebSocket Client Loop
# ─────────────────────────────────────────────────────────────
async def run_client(host: str, port: int, enable_gpio: bool, enable_oled: bool):
    import websockets

    uri = f"ws://{host}:{port}"
    hw = PiHardwareManager(enable_gpio=enable_gpio, enable_oled=enable_oled)

    # Clear terminal once
    os.system("cls" if os.name == "nt" else "clear")
    print(f"{Fore.CYAN}Connecting to NotePulse Laptop Server at {uri} ...")

    while True:
        try:
            async with websockets.connect(uri, ping_interval=20, ping_timeout=10) as ws:
                print(f"{Fore.GREEN}✓ Connected successfully to NotePulse Brain!")
                time.sleep(0.5)
                os.system("cls" if os.name == "nt" else "clear")

                async for message in ws:
                    try:
                        data = json.loads(message)
                        if data.get("type") == "status":
                            continue

                        status = data.get("status", "LIVE")
                        tuning_status = data.get("tuning_status", "UNKNOWN")
                        cents_off = data.get("cents_off", 0.0)
                        note = data.get("note", "--")
                        freq = data.get("frequency", 0.0)
                        conf = data.get("confidence", 0.0)

                        # Update Terminal HUD
                        render_terminal_hud(data, host)

                        # Update Physical Hardware
                        hw.update_leds(status, tuning_status, cents_off)
                        hw.update_oled(note, freq, cents_off, conf, status)

                    except json.JSONDecodeError:
                        pass

        except (websockets.exceptions.ConnectionClosedError, OSError) as e:
            print(f"\n{Fore.RED}Connection lost. Retrying in 2 seconds... ({e})")
            hw.update_leds("SILENCE", "UNKNOWN", 0.0)
            await asyncio.sleep(2)
        except KeyboardInterrupt:
            print(f"\n{Fore.YELLOW}Exiting NotePulse Pi Client...")
            hw.cleanup()
            break


def main():
    parser = argparse.ArgumentParser(description="NotePulse Raspberry Pi Hardware Telemetry Client")
    parser.add_argument("--host", type=str, default="127.0.0.1",
                        help="IP address of the laptop running the NotePulse server (e.g. 192.168.1.50)")
    parser.add_argument("--port", type=int, default=8765,
                        help="Port of the NotePulse WebSocket server (default: 8765)")
    parser.add_argument("--no-gpio", action="store_true",
                        help="Disable GPIO hardware control (terminal HUD only)")
    parser.add_argument("--no-oled", action="store_true",
                        help="Disable I2C OLED display")
    args = parser.parse_args()

    try:
        asyncio.run(run_client(
            host=args.host,
            port=args.port,
            enable_gpio=not args.no_gpio,
            enable_oled=not args.no_oled
        ))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
