# fre·fab SAT-01 (Saturn Rotary Controller) - Safe Mode Recovery Handler
# Firmware v1.1.2 | Hardware: Waveshare RP2040-Zero (CircuitPython 10.x)
#
# Original code Copyright (c) FreFab - Licensed under CC BY-NC-SA 4.0

import time
import board
import digitalio
import microcontroller

# Check the dial push button (GP2, active-low) before auto-rebooting.
# If the button is held while entering Safe Mode, STAY in Safe Mode so
# CIRCUITPY remains mounted for emergency file recovery even if the onboard
# hardware RESET button is damaged or inaccessible inside the enclosure.
btn = digitalio.DigitalInOut(board.GP2)
try:
    btn.direction = digitalio.Direction.INPUT
    btn.pull = digitalio.Pull.UP
    time.sleep(0.02)
    hold_for_recovery = not btn.value
finally:
    btn.deinit()

if not hold_for_recovery:
    # Unattended brownout/watchdog Safe Mode -> auto-recover after 2 seconds
    time.sleep(2.0)
    microcontroller.reset()
