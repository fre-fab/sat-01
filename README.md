# fre·fab SAT-01 — Firmware (`v1.1.2`)

Open-source CircuitPython USB HID firmware, wiring guide, and visual manual for the **FreFab Saturn `SAT-01`** rotary desk controller (Waveshare RP2040-Zero + KY-040 rotary encoder).

> **3D Print Files (MakerWorld Exclusive):** The printable `.3mf` enclosure files for `SAT-01` are hosted exclusively on MakerWorld: **[SAT-01 on MakerWorld](https://makerworld.com/en/models/3974293-sat-01-minimalist-usb-c-rotary-knob-rp2040)**. This repository contains only the open-source firmware, wiring documentation, and reference graphics.

---

## Controls & Modes

![SAT-01 Controls and Modes](docs/sat-01-controls.svg)

| Gesture | **Media** (`Warm White` `#FFE6C3`) | **Code / SQL** (`Mandarin` `#FF4600`) | **Settings** (`Mint Green` `#00DC6E`) |
| :--- | :--- | :--- | :--- |
| **Turn CW / CCW** | Volume Up / Down | Slow: Word select (`Shift+Opt/Ctrl+←/→`)<br>Fast: Line select (`Shift+↑/↓`) | LED brightness (`10% – 100%`, live) |
| **Press + Turn** | Next / Previous Track | Horizontal cursor move (`→` / `←`) | Fast-turn threshold (`25 – 120 ms` + pulse) |
| **Single Click** | Play / Pause | Toggle comment (`Cmd+/` or `Ctrl+/`) | Cycle LED style: `1×` Off · `2×` 25% glow · `3×` Full |
| **Long Press** | **Mute** (`0.8 s`, system-wide) | **Run Query / Cell** (`0.8 s`, `Cmd/Ctrl+Enter`) | Toggle OS (`1.0 s`): `2×` White macOS · `2×` Blue Windows |
| **Double Click** | Switch to Code / SQL | Switch to Media | Save to NVM & exit |
| **Triple Click** | Enter Settings | Enter Settings | Save to NVM & exit |

*Mode 2 (**Code / SQL**) works out of the box in BigQuery, VS Code, DataGrip, Jupyter, and most code/SQL editors.*

---

## Wiring & Pinout

![SAT-01 Wiring and Pinout](docs/sat-01-wiring.svg)

| Component | Pin | RP2040-Zero Pin | Notes |
| :--- | :--- | :--- | :--- |
| KY-040 Encoder | `CLK` | `GP0` | Quadrature input A |
| KY-040 Encoder | `DT` | `GP1` | Quadrature input B |
| KY-040 Button | `SW` | `GP2` | Active-low (`Pull.UP`); also safe-boot trigger |
| KY-040 Power | `+` | `3V3` | **Never connect to `5V`** (RP2040 GPIO is 3.3 V max) |
| KY-040 Ground | `GND` | `GND` | Common ground |
| Status LED | WS2812 | `GP16` (`board.NEOPIXEL`) | Onboard RGB LED routed through the periscope channel |

---

## Hardware Bill of Materials (BOM)

| Part | Qty | Spec / Notes |
| :--- | :---: | :--- |
| Waveshare RP2040-Zero | 1 | Bare PCB (`23.94 × 17.99 × 1.02 mm`, USB-C, no pre-soldered headers) |
| KY-040 Rotary Encoder | 1 | Standard breakout module with M7 panel nut & flat washer (D-shaft `Ø 6 mm`) |
| M8 Fender Washers *(optional)* | 11 | `Ø 30 × 1.4 mm` steel (`5×` base + `6×` dial for weighted feel; prints work rattle-free with or without) |
| Flat Silicone Feet *(optional)* | 6 | `Ø 10 × 2.5 mm` self-adhesive (auto-recessed `2.08 mm` pockets) |
| Light Pipe *(optional)* | 1 | `~48 mm` piece of `Ø 2.0 mm` PMMA end-glow fiber (or clear `1.75 mm` PETG/PLA filament) |
| USB-C Data Cable | 1 | Slim straight plug (`<= 11.5 × 6.0 mm`), supple braided/silicone `<= Ø 3.5 mm` cable |

---

## Flashing & Updating

- **Target runtime:** CircuitPython `10.3.x` (`waveshare_rp2040_zero`)
- **Required libraries** (from the official Adafruit CircuitPython 10.x Bundle):
  - `CIRCUITPY/lib/adafruit_hid/` (`__init__.mpy`, `consumer_control.mpy`, `consumer_control_code.mpy`, `keyboard.mpy`, `keycode.mpy`)
  - `CIRCUITPY/lib/neopixel.mpy`

### Steps
1. On a fresh RP2040-Zero, copy the `waveshare_rp2040_zero` CircuitPython `.uf2` in bootloader mode.
2. On an already-flashed `SAT-01`, **hold the dial button (`GP2`) while plugging in USB-C** (`CIRCUITPY` mounts read/write; LED blinks 3× mint green).
3. Copy all 4 files from `firmware/` to the root of `CIRCUITPY`:
   - `boot.py`
   - `code.py`
   - `safemode.py`
   - `frefab_id.py`
4. Copy `adafruit_hid/` and `neopixel.mpy` into `CIRCUITPY/lib/`.
5. Safely eject `CIRCUITPY`, unplug, and plug back in **without** holding the button (`boot.py` takes effect on hard power-cycle).

---

## USB Architecture & Diagnostics

- **Pure USB HID (normal mode):** Disables Mass Storage (`CIRCUITPY`), CDC Serial (REPL), and MIDI; remounts `/` read-only (safe to unplug anytime without ejecting while `microcontroller.nvm` stays writable); exposes strictly `KEYBOARD` + `CONSUMER_CONTROL` (no Mouse HID).
- **Device identity (`frefab_id.py`):** Sets ASCII USB descriptors (`manufacturer="FreFab"`, `product="FreFab SAT-01"`) in both normal and maintenance modes while preserving the board's native VID/PID (no VID/PID spoofing). The identity string is verified and coupled to the NVM layout signature (`0x55`).
- **Diagnostics:** Release default is `DIAGNOSTIC_LED = False` so the LED remains completely dark when the host PC sleeps. If troubleshooting USB enumeration on a locked-down laptop, temporarily set `DIAGNOSTIC_LED = True` in `code.py` (`Dim Red` = waiting for USB host, `Dim Cyan` = USB OK / waiting for HID, `Warm White` = active).

---

## Custom Modes & Contributions

Want to use `SAT-01` with a different workflow (e.g. photo/video editing, CAD, Figma, or spreadsheets) and don't code? Open an **Issue** on GitHub or leave a comment/DM on MakerWorld — I enjoy exploring new use cases and am happy to add helpful modes to the firmware.

Developers are welcome to **fork** the repository and open a **Pull Request** (contributions follow the same `CC BY-NC-SA 4.0` license).

---

## Licensing

- **Original `fre·fab` firmware, documentation, and graphics** (`boot.py`, `code.py`, `safemode.py`, `frefab_id.py`, `README.md`, `docs/*.svg`): Copyright © FreFab, licensed under **CC BY-NC-SA 4.0** (see [LICENSE](LICENSE)).
- **Third-party CircuitPython runtime & libraries** (`adafruit_hid`, `neopixel`): Licensed under the **MIT License** (original copyright notices preserved).
