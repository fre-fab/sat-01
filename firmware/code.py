# fre·fab SAT-01 (Saturn Rotary Controller) - Main Firmware
# Firmware v1.1.2 | Hardware: Waveshare RP2040-Zero + KY-040 (CircuitPython 10.x)
#
# Original code Copyright (c) FreFab - Licensed under CC BY-NC-SA 4.0
# Third-party Adafruit CircuitPython libraries (adafruit_hid, neopixel) are
# licensed under the MIT License - original copyright notices apply.

import time

try:
    import traceback
except ImportError:
    traceback = None

from frefab_id import (
    DISPLAY_BRAND,
    FIRMWARE_VERSION,
    MODEL_CODE,
    nvm_magic,
    verify_identity,
)

# =============================================================================
# 1. Firmware Identity & Defaults
# =============================================================================
FIRMWARE_BRAND = DISPLAY_BRAND
FIRMWARE_MODEL = MODEL_CODE

# Set True while troubleshooting corporate laptops to show boot stage on GP16:
#   Off        = No 5V power (cable/port issue)
#   Dim Red    = 5V OK, waiting for USB enumeration (data lines or OS/EDR block)
#   Dim Cyan   = USB connected, waiting for HID endpoints
#   Warm White = Fully active in Media mode
# Set False for everyday use so the LED stays completely off during PC sleep.
DIAGNOSTIC_LED = False

ENABLE_FILE_LOG = False   # Keep False for 100% power-cut proof read-only flash
DEFAULT_BRIGHTNESS = 0.8  # Base LED brightness (0.1 - 1.0), adjustable in Settings
DEFAULT_LED_MODE = 0      # 0 = Off after pulse, 1 = Subtle 25% glow, 2 = Full on
DEFAULT_FAST_TURN_MS = 55 # BigQuery line vs. word threshold (25 - 120 ms)
DEFAULT_IS_MAC = True     # True = macOS (Cmd/Option), False = Windows (Ctrl)
IDLE_GLOW_SCALE = 0.25    # Resting brightness factor for LED mode 1 (Subtle glow)


def _write_log(entry):
    """Print status/errors to USB serial console (maintenance mode only)."""
    print(entry)
    if not ENABLE_FILE_LOG:
        return
    try:
        with open("/error.log", "a") as log:
            log.write(entry + "\n")
            log.flush()
    except OSError:
        pass


def log_event(message):
    _write_log(f"[{time.monotonic():8.2f}s] INFO  | {message}")


def log_error(context, exc):
    if traceback is not None:
        try:
            tb_text = "".join(traceback.format_exception(exc)).strip()
        except TypeError:
            tb_text = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            ).strip()
    else:
        tb_text = repr(exc)
    _write_log(f"[{time.monotonic():8.2f}s] ERROR | {context}: {tb_text}")


def main():
    log_event(f"--- Boot {FIRMWARE_BRAND} {FIRMWARE_MODEL} FW v{FIRMWARE_VERSION} ---")

    import board
    import digitalio
    import microcontroller
    import neopixel
    import rotaryio
    import supervisor
    import usb_cdc
    import usb_hid
    from micropython import const
    from watchdog import WatchDogMode

    from adafruit_hid.consumer_control import ConsumerControl
    from adafruit_hid.consumer_control_code import ConsumerControlCode
    from adafruit_hid.keyboard import Keyboard
    from adafruit_hid.keycode import Keycode

    # =========================================================================
    # 2. Hardware Pinout (Waveshare RP2040-Zero + KY-040)
    # =========================================================================
    PIN_ENCODER_CLK = board.GP0
    PIN_ENCODER_DT = board.GP1
    PIN_BUTTON = board.GP2
    PIN_NEOPIXEL = board.NEOPIXEL  # Onboard WS2812 on GP16

    # =========================================================================
    # 3. Timing & Input Tuning
    # =========================================================================
    ENCODER_DIVISOR = 4
    ENCODER_INVERT = False
    DOUBLE_CLICK_MS = 450
    ACTION_LONG_PRESS_MS = 800     # Media: Mute | BigQuery: Run Query (Cmd/Ctrl+Enter)
    SETTINGS_LONG_PRESS_MS = 1000  # Settings: Toggle macOS <-> Windows
    DEBOUNCE_MS = 40
    POST_HOLD_DEBOUNCE_MS = 140
    RELEASE_DEADZONE_MS = 250
    TRACK_SKIP_COOLDOWN_MS = 350
    IDLE_WAKE_MS = 5000            # Send Shift first in Media after 5s idle (S3 wake)
    BOOT_GRACE_MS = 15000          # Never software-reset during first 15s after boot

    # =========================================================================
    # 4. Modes, LED Styles, Colors & NVM Layout
    # =========================================================================
    MODE_MEDIA = const(1)
    MODE_BIGQUERY = const(2)
    MODE_SETTINGS = const(5)

    LED_MODE_OFF = const(0)   # Pulse on mode switch only
    LED_MODE_GLOW = const(1)  # Subtle 25% idle glow + 100% pulse on switch
    LED_MODE_ON = const(2)    # Continuous 100% brightness

    MODE_COLORS = {
        MODE_MEDIA: (255, 230, 195),     # Warm White (#FFE6C3)
        MODE_BIGQUERY: (255, 70, 0),     # Mandarin Orange (#FF4600)
        MODE_SETTINGS: (0, 220, 110),    # Mint Green (#00DC6E)
    }

    MODE_NAMES = {
        MODE_MEDIA: "Media",
        MODE_BIGQUERY: "Code/SQL",
        MODE_SETTINGS: "Settings",
    }

    COLOR_OS_MAC = (255, 255, 255)       # Crisp White (2 blinks = macOS)
    COLOR_OS_WIN = (30, 120, 255)        # Blue (2 blinks = Windows)
    COLOR_MAINTENANCE = (0, 220, 110)    # Mint Green (3 blinks = Maintenance mode)
    COLOR_DIAG_WAIT_USB = (180, 20, 0)   # Dim Red = 5V OK, waiting for USB host
    COLOR_DIAG_WAIT_HID = (0, 160, 220)  # Dim Cyan = USB OK, waiting for HID
    DIAG_BRIGHTNESS = 0.15

    verify_identity()
    NVM_MAGIC = nvm_magic()  # Derived from device identity; resolves to 0x55

    # =========================================================================
    # 5. Maintenance Detection & Hardware Watchdog (Normal Mode Only)
    # =========================================================================
    # Maintenance mode is active when GP2 was held at boot (boot.py left REPL +
    # CIRCUITPY enabled). Never run watchdog or auto-resets in maintenance mode
    # so CIRCUITPY stays stably mounted for file editing.
    maintenance_mode = usb_cdc.console is not None

    wdt = None
    if not maintenance_mode:
        try:
            wdt = microcontroller.watchdog
            wdt.timeout = 5.0  # RP2040 max is 8.3s; recovers hangs within 5s
            wdt.mode = WatchDogMode.RESET
        except Exception as exc:
            log_error("Watchdog init skipped", exc)
            wdt = None

    def feed_wdt():
        if wdt is not None:
            wdt.feed()

    # =========================================================================
    # 6. Status LED Helpers
    # =========================================================================
    pixel = neopixel.NeoPixel(
        PIN_NEOPIXEL, 1, brightness=1.0, pixel_order=neopixel.GRB, auto_write=False
    )

    def set_led(r, g, b, level):
        pixel[0] = (int(r * level), int(g * level), int(b * level))
        pixel.show()

    def set_diag_led(color_rgb):
        if DIAGNOSTIC_LED:
            set_led(color_rgb[0], color_rgb[1], color_rgb[2], DIAG_BRIGHTNESS)
        else:
            set_led(0, 0, 0, 0.0)

    # =========================================================================
    # 7. USB Connection & Hardware Peripheral Setup
    # =========================================================================
    set_diag_led(COLOR_DIAG_WAIT_USB)

    if not supervisor.runtime.usb_connected:
        log_event("Waiting for USB host connection...")
        while not supervisor.runtime.usb_connected:
            feed_wdt()
            time.sleep(0.25)

    set_diag_led(COLOR_DIAG_WAIT_HID)

    # Give Windows/macOS/dock 1.5s to finish attaching standard HID drivers
    for _ in range(15):
        feed_wdt()
        time.sleep(0.1)

    encoder = rotaryio.IncrementalEncoder(
        PIN_ENCODER_CLK, PIN_ENCODER_DT, divisor=ENCODER_DIVISOR
    )

    sw = digitalio.DigitalInOut(PIN_BUTTON)
    sw.direction = digitalio.Direction.INPUT
    sw.pull = digitalio.Pull.UP

    # Wait cleanly until Keyboard and ConsumerControl HID endpoints are ready
    last_hid_err = None
    while True:
        feed_wdt()
        if not supervisor.runtime.usb_connected:
            set_diag_led(COLOR_DIAG_WAIT_USB)
            time.sleep(0.25)
            continue
        set_diag_led(COLOR_DIAG_WAIT_HID)
        try:
            kbd = Keyboard(usb_hid.devices)
            cc = ConsumerControl(usb_hid.devices)
            break
        except Exception as exc:
            err_str = repr(exc)
            if err_str != last_hid_err:
                log_error("Waiting for USB HID", exc)
                last_hid_err = err_str
            time.sleep(0.3)

    log_event("USB HID endpoints ready (Keyboard + ConsumerControl)")

    # =========================================================================
    # 8. Wrap-Safe Millisecond Timers & NVM Persistence
    # =========================================================================
    _TICKS_PERIOD = const(1 << 29)
    _TICKS_MAX = const(_TICKS_PERIOD - 1)
    _TICKS_HALFPERIOD = const(_TICKS_PERIOD // 2)

    def ticks_ms():
        return supervisor.ticks_ms()

    def ticks_add(ticks, delta):
        return (ticks + delta) % _TICKS_PERIOD

    def ticks_diff(ticks1, ticks2):
        diff = (ticks1 - ticks2) & _TICKS_MAX
        return ((diff + _TICKS_HALFPERIOD) & _TICKS_MAX) - _TICKS_HALFPERIOD

    def load_settings():
        try:
            if microcontroller.nvm[0] != NVM_MAGIC:
                return (
                    DEFAULT_BRIGHTNESS,
                    DEFAULT_LED_MODE,
                    DEFAULT_FAST_TURN_MS,
                    DEFAULT_IS_MAC,
                )
            b_val = max(1, min(10, microcontroller.nvm[2])) / 10.0
            l_val = microcontroller.nvm[3]
            if l_val not in (LED_MODE_OFF, LED_MODE_GLOW, LED_MODE_ON):
                l_val = DEFAULT_LED_MODE
            f_val = max(25, min(120, microcontroller.nvm[4]))
            m_val = microcontroller.nvm[5] == 1
            return b_val, l_val, f_val, m_val
        except Exception as exc:
            log_error("NVM read failed, using defaults", exc)
            return (
                DEFAULT_BRIGHTNESS,
                DEFAULT_LED_MODE,
                DEFAULT_FAST_TURN_MS,
                DEFAULT_IS_MAC,
            )

    def save_settings(b_val, l_val, f_val, m_val):
        payload = bytes([
            NVM_MAGIC,
            MODE_MEDIA,
            int(round(b_val * 10)),
            l_val,
            f_val,
            1 if m_val else 0,
        ])
        try:
            if bytes(microcontroller.nvm[0:6]) != payload:
                microcontroller.nvm[0:6] = payload
        except Exception as exc:
            log_error("NVM write skipped", exc)

    # Always boot safely into Media mode; load persisted preferences from NVM
    mode = MODE_MEDIA
    previous_mode = MODE_MEDIA
    brightness, led_mode, fast_turn_ms, is_mac = load_settings()

    def resting_level(active_mode):
        if active_mode == MODE_SETTINGS:
            return brightness
        if led_mode == LED_MODE_ON:
            return brightness
        if led_mode == LED_MODE_GLOW:
            return max(0.05, brightness * IDLE_GLOW_SCALE)
        return 0.0

    def restore_mode_led(active_mode):
        r, g, b = MODE_COLORS[active_mode]
        set_led(r, g, b, resting_level(active_mode))

    def show_mode_feedback(active_mode):
        r, g, b = MODE_COLORS[active_mode]
        if active_mode == MODE_SETTINGS:
            set_led(r, g, b, brightness)
            return
        for step in (0.2, 0.5, 0.85, 1.0, 1.0, 0.7, 0.35):
            feed_wdt()
            set_led(r, g, b, brightness * step)
            time.sleep(0.055)
        restore_mode_led(active_mode)

    def blink_settings_confirmation(color_rgb, count):
        r, g, b = color_rgb
        for _ in range(count):
            feed_wdt()
            set_led(0, 0, 0, 0.0)
            time.sleep(0.11)
            set_led(r, g, b, brightness)
            time.sleep(0.14)
        set_led(*MODE_COLORS[MODE_SETTINGS], brightness)

    def pulse_action_confirmation(active_mode):
        """Brief confirmation flash when a long-press action fires (Mute / Run)."""
        r, g, b = MODE_COLORS[active_mode]
        feed_wdt()
        set_led(r, g, b, brightness)
        time.sleep(0.12)
        restore_mode_led(active_mode)

    # =========================================================================
    # 9. Mode HID Actions (Cleanly Separated from Main Loop)
    # =========================================================================
    track_skip_until = None

    def handle_turn(active_mode, clockwise, pressed, dt_ms, now, wake_needed=False):
        nonlocal track_skip_until

        if active_mode == MODE_MEDIA:
            if wake_needed:
                kbd.send(Keycode.SHIFT)
            if pressed:
                if track_skip_until is None:
                    cc.send(
                        ConsumerControlCode.SCAN_NEXT_TRACK
                        if clockwise
                        else ConsumerControlCode.SCAN_PREVIOUS_TRACK
                    )
                    track_skip_until = ticks_add(now, TRACK_SKIP_COOLDOWN_MS)
            else:
                cc.send(
                    ConsumerControlCode.VOLUME_INCREMENT
                    if clockwise
                    else ConsumerControlCode.VOLUME_DECREMENT
                )

        elif active_mode == MODE_BIGQUERY:
            if pressed:
                # Pure Keyboard HID horizontal navigation (no Mouse HID required)
                kbd.send(Keycode.RIGHT_ARROW if clockwise else Keycode.LEFT_ARROW)
            else:
                if dt_ms < fast_turn_ms:
                    # Fast turn: select line by line
                    arrow = Keycode.DOWN_ARROW if clockwise else Keycode.UP_ARROW
                    kbd.send(Keycode.SHIFT, arrow)
                else:
                    # Slow turn: select word by word (Option on macOS, Ctrl on Windows)
                    mod = Keycode.OPTION if is_mac else Keycode.CONTROL
                    arrow = Keycode.RIGHT_ARROW if clockwise else Keycode.LEFT_ARROW
                    kbd.send(Keycode.SHIFT, mod, arrow)

    def handle_click(active_mode, wake_needed=False):
        if active_mode == MODE_MEDIA:
            if wake_needed:
                kbd.send(Keycode.SHIFT)
            cc.send(ConsumerControlCode.PLAY_PAUSE)
        elif active_mode == MODE_BIGQUERY:
            # Toggle line comment (Cmd+/ on macOS, Ctrl+/ on Windows)
            kbd.send(
                Keycode.COMMAND if is_mac else Keycode.CONTROL,
                Keycode.FORWARD_SLASH,
            )

    def handle_long_press(active_mode, wake_needed=False):
        if active_mode == MODE_MEDIA:
            if wake_needed:
                kbd.send(Keycode.SHIFT)
            cc.send(ConsumerControlCode.MUTE)
        elif active_mode == MODE_BIGQUERY:
            # Run Query in BigQuery Studio (Cmd+Enter on macOS, Ctrl+Enter on Windows)
            kbd.send(
                Keycode.COMMAND if is_mac else Keycode.CONTROL,
                Keycode.ENTER,
            )

    # =========================================================================
    # 10. Runtime State & Non-Blocking Main Loop
    # =========================================================================
    boot_now = ticks_ms()
    boot_grace_done = False

    last_pos = encoder.position
    last_turn_time = ticks_add(boot_now, -1000)

    sw_pressed = not sw.value
    sw_debounce_until = None
    press_start_time = boot_now
    turned_while_pressed = False
    long_press_handled = sw_pressed  # Ignore button if still held from maintenance boot
    ignore_turn_until = None

    click_count = 0
    last_click_time = boot_now

    preview_until = None
    last_pulse_state = None

    last_activity_time = boot_now
    is_idle = False

    usb_lost_since = None
    last_loop_err = None
    last_loop_err_time = 0.0

    log_event(
        f"Ready | Mode: {MODE_NAMES[mode]} | OS: {'macOS' if is_mac else 'Windows'}"
        f" | LED: {led_mode} | Maintenance: {maintenance_mode}"
    )
    if maintenance_mode:
        # 3 quick green blinks confirm safe-boot / CIRCUITPY file access is active
        for _ in range(3):
            set_led(*COLOR_MAINTENANCE, brightness * 0.5)
            time.sleep(0.09)
            set_led(0, 0, 0, 0.0)
            time.sleep(0.09)
    show_mode_feedback(mode)

    while True:
        try:
            feed_wdt()
            now = ticks_ms()

            if not boot_grace_done and ticks_diff(now, boot_now) >= BOOT_GRACE_MS:
                boot_grace_done = True

            # 0. Wait quietly during sleep/reboot; try S3 wake on user input
            if not supervisor.runtime.usb_connected:
                if usb_lost_since is None:
                    usb_lost_since = now
                    set_diag_led(COLOR_DIAG_WAIT_USB)
                if (
                    not maintenance_mode
                    and boot_grace_done
                    and ticks_diff(now, usb_lost_since) >= 3000
                ):
                    if (encoder.position != last_pos) or (not sw.value):
                        last_pos = encoder.position
                        try:
                            kbd.send(Keycode.SHIFT)
                        except Exception:
                            pass
                        for _ in range(15):
                            feed_wdt()
                            if supervisor.runtime.usb_connected:
                                break
                            time.sleep(0.1)
                        if not supervisor.runtime.usb_connected:
                            log_event("User input while USB stalled -> clean reset")
                            microcontroller.reset()
                time.sleep(0.05)
                continue

            elif usb_lost_since is not None:
                usb_lost_since = None
                restore_mode_led(mode)

            # Clear expired non-blocking timers
            if ignore_turn_until is not None and ticks_diff(ignore_turn_until, now) <= 0:
                ignore_turn_until = None
            if sw_debounce_until is not None and ticks_diff(sw_debounce_until, now) <= 0:
                sw_debounce_until = None
            if preview_until is not None and ticks_diff(preview_until, now) <= 0:
                preview_until = None
            if track_skip_until is not None and ticks_diff(track_skip_until, now) <= 0:
                track_skip_until = None

            if not is_idle and ticks_diff(now, last_activity_time) >= IDLE_WAKE_MS:
                is_idle = True

            # 1. Hardware-filtered quadrature encoder readout
            pos = encoder.position
            delta = pos - last_pos
            if delta != 0:
                last_pos = pos
                in_deadzone = (not sw_pressed) and (ignore_turn_until is not None)
                if not in_deadzone and not (sw_pressed and long_press_handled):
                    was_idle = is_idle
                    is_idle = False
                    last_activity_time = now

                    clockwise = (delta > 0) if not ENCODER_INVERT else (delta < 0)
                    steps = min(abs(delta), 3)

                    for _ in range(steps):
                        if sw_pressed:
                            turned_while_pressed = True
                            last_turn_time = now
                            if mode == MODE_SETTINGS:
                                fast_turn_ms = max(
                                    25, min(120, fast_turn_ms + (5 if clockwise else -5))
                                )
                                preview_until = ticks_add(now, 1200)
                            else:
                                handle_turn(mode, clockwise, True, 0, now, was_idle)
                                was_idle = False
                        else:
                            dt_ms = 1000 if was_idle else ticks_diff(now, last_turn_time)
                            last_turn_time = now
                            if mode == MODE_SETTINGS:
                                preview_until = None
                                last_pulse_state = None
                                brightness = round(
                                    max(
                                        0.1,
                                        min(1.0, brightness + (0.1 if clockwise else -0.1)),
                                    ),
                                    1,
                                )
                                set_led(*MODE_COLORS[MODE_SETTINGS], brightness)
                            else:
                                handle_turn(mode, clockwise, False, dt_ms, now, was_idle)
                                was_idle = False

            # 2. Push-button press & release handling
            raw_pressed = not sw.value
            if raw_pressed != sw_pressed and sw_debounce_until is None:
                sw_pressed = raw_pressed
                if sw_pressed:
                    press_start_time = now
                    turned_while_pressed = False
                    long_press_handled = False
                    sw_debounce_until = ticks_add(now, DEBOUNCE_MS)
                else:
                    if turned_while_pressed or long_press_handled:
                        click_count = 0
                        sw_debounce_until = ticks_add(now, POST_HOLD_DEBOUNCE_MS)
                        ignore_turn_until = ticks_add(now, RELEASE_DEADZONE_MS)
                        last_turn_time = ticks_add(now, -1000)
                        track_skip_until = None
                    else:
                        sw_debounce_until = ticks_add(now, DEBOUNCE_MS)
                        click_count += 1
                        last_click_time = now

            # 3. Long press (stationary hold)
            if (
                sw_pressed
                and not turned_while_pressed
                and not long_press_handled
            ):
                hold_threshold = (
                    SETTINGS_LONG_PRESS_MS
                    if mode == MODE_SETTINGS
                    else ACTION_LONG_PRESS_MS
                )
                if ticks_diff(now, press_start_time) >= hold_threshold:
                    was_idle = is_idle
                    long_press_handled = True
                    click_count = 0
                    is_idle = False
                    last_activity_time = now
                    if mode == MODE_SETTINGS:
                        is_mac = not is_mac
                        log_event(f"Settings OS -> {'macOS' if is_mac else 'Windows'}")
                        blink_settings_confirmation(
                            COLOR_OS_MAC if is_mac else COLOR_OS_WIN, 2
                        )
                    else:
                        handle_long_press(mode, was_idle)
                        pulse_action_confirmation(mode)

            # 4. Triple click -> Enter / Exit Settings (saves to NVM on exit)
            if click_count >= 3 and not sw_pressed:
                is_idle = False
                last_activity_time = now
                preview_until = None
                last_pulse_state = None
                if mode != MODE_SETTINGS:
                    previous_mode = mode
                    mode = MODE_SETTINGS
                    log_event("Entered Settings mode")
                    show_mode_feedback(MODE_SETTINGS)
                else:
                    mode = previous_mode
                    save_settings(brightness, led_mode, fast_turn_ms, is_mac)
                    log_event(f"Saved settings -> {MODE_NAMES[mode]}")
                    show_mode_feedback(mode)
                click_count = 0

            # 5. Single & Double click (once triple-click window expires)
            elif (
                click_count > 0
                and not sw_pressed
                and ticks_diff(now, last_click_time) > DOUBLE_CLICK_MS
            ):
                was_idle = is_idle
                is_idle = False
                last_activity_time = now

                if click_count == 2:
                    preview_until = None
                    last_pulse_state = None
                    if mode == MODE_SETTINGS:
                        mode = previous_mode
                        save_settings(brightness, led_mode, fast_turn_ms, is_mac)
                        log_event(f"Saved settings -> {MODE_NAMES[mode]}")
                    else:
                        mode = MODE_BIGQUERY if mode == MODE_MEDIA else MODE_MEDIA
                        log_event(f"Mode switched -> {MODE_NAMES[mode]}")
                    show_mode_feedback(mode)

                elif click_count == 1:
                    if mode == MODE_SETTINGS:
                        preview_until = None
                        last_pulse_state = None
                        led_mode = (led_mode + 1) % 3
                        log_event(f"Settings LED mode -> {led_mode}")
                        blink_settings_confirmation(
                            MODE_COLORS[MODE_SETTINGS], led_mode + 1
                        )
                    else:
                        handle_click(mode, was_idle)

                click_count = 0

            # 6. Live speed-threshold pulse preview inside Settings
            if mode == MODE_SETTINGS:
                in_speed_preview = (sw_pressed and turned_while_pressed) or (
                    preview_until is not None
                )
                if in_speed_preview:
                    pulse_on = ((now // fast_turn_ms) % 2 == 0)
                    if pulse_on != last_pulse_state:
                        set_led(
                            *MODE_COLORS[MODE_SETTINGS],
                            brightness if pulse_on else brightness * 0.08,
                        )
                        last_pulse_state = pulse_on
                elif last_pulse_state is not None:
                    set_led(*MODE_COLORS[MODE_SETTINGS], brightness)
                    last_pulse_state = None

            time.sleep(0.001)

        except Exception as exc:
            feed_wdt()
            err_str = repr(exc)
            now_s = time.monotonic()
            if err_str != last_loop_err or (now_s - last_loop_err_time) > 30.0:
                log_error("Main loop error", exc)
                last_loop_err = err_str
                last_loop_err_time = now_s
            if isinstance(exc, OSError) and boot_grace_done and not maintenance_mode:
                log_event("USB OSError -> forcing clean reset")
                set_led(0, 0, 0, 0.0)
                time.sleep(0.1)
                microcontroller.reset()
            time.sleep(0.3)


try:
    main()
except Exception as fatal_exc:
    log_error("FATAL crash", fatal_exc)
    raise
