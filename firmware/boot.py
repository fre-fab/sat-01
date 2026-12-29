# fre·fab SAT-01 (Saturn Rotary Controller) - USB Boot Configuration
# Firmware v1.1.2 | Hardware: Waveshare RP2040-Zero (CircuitPython 10.x)
#
# Original code Copyright (c) FreFab - Licensed under CC BY-NC-SA 4.0
# Third-party CircuitPython runtime & libraries remain under their MIT licenses.

import time
import board
import digitalio
import storage
import supervisor
import usb_cdc
import usb_hid

from frefab_id import DISPLAY_BRAND, MODEL_CODE, apply_usb_identity

try:
    import usb_midi
except ImportError:
    usb_midi = None

# Always expose authentic FreFab USB descriptors in both normal and maintenance modes
# while preserving the board's native VID/PID (no VID/PID spoofing).
try:
    apply_usb_identity(supervisor)
except Exception:
    pass

# Read KY-040 push button on GP2 during boot (active-low via internal Pull.UP).
# SAFE-BOOT / MAINTENANCE MODE: Hold the dial button while plugging in USB to
# keep CIRCUITPY (read/write) and USB serial REPL mounted — critical when the
# onboard RP2040-Zero reset button is inaccessible or damaged.
PIN_MAINTENANCE_BUTTON = board.GP2

btn = digitalio.DigitalInOut(PIN_MAINTENANCE_BUTTON)
try:
    btn.direction = digitalio.Direction.INPUT
    btn.pull = digitalio.Pull.UP
    time.sleep(0.02)  # Allow pull-up voltage to settle
    maintenance_mode = not btn.value
finally:
    # Always release GP2 so code.py can claim it cleanly
    btn.deinit()

if maintenance_mode:
    # Explicitly guarantee CIRCUITPY stays mounted read/write to the host PC
    try:
        storage.enable_usb_drive()
    except Exception:
        pass
    print(f"{DISPLAY_BRAND} {MODEL_CODE}: MAINTENANCE MODE (GP2 held) - CIRCUITPY + REPL enabled")
else:
    # Normal operating mode: corporate-friendly pure USB HID + read-only flash.
    # Disables Mass Storage (CIRCUITPY), CDC Serial (REPL), and USB MIDI.
    storage.disable_usb_drive()
    try:
        storage.remount("/", readonly=True)  # Power-cut proof FAT (NVM remains writable)
    except Exception:
        pass

    usb_cdc.disable()

    if usb_midi is not None:
        usb_midi.disable()

    # Expose only the exact HID devices required by code.py
    # (matches a standard keyboard with media/volume keys; no Mouse HID).
    usb_hid.enable(
        (
            usb_hid.Device.KEYBOARD,
            usb_hid.Device.CONSUMER_CONTROL,
        )
    )
