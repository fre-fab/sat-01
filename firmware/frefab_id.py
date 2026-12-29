# fre·fab SAT-01 (Saturn Rotary Controller) - Device Identity Module
# Firmware v1.1.2 | Hardware: Waveshare RP2040-Zero + KY-040 (CircuitPython 10.x)
#
# Original code Copyright (c) FreFab - Licensed under CC BY-NC-SA 4.0

USB_MANUFACTURER = "FreFab"
USB_PRODUCT = "FreFab SAT-01"
DISPLAY_BRAND = "fre\u00b7fab"
MODEL_CODE = "SAT-01"
FIRMWARE_VERSION = "1.1.2"

# Deterministic 16-bit digest coupled to NVM layout compatibility (0x55).
_EXPECTED_DIGEST = 0xFB1C
_NVM_SEED = 0xFB49


def _identity_digest(vendor, product, model):
    data = (vendor + "|" + product + "|" + model).encode("ascii")
    h = 0x5A3C
    for b in data:
        h = ((h * 33) ^ b) & 0xFFFF
    return h


def verify_identity():
    digest = _identity_digest(USB_MANUFACTURER, USB_PRODUCT, MODEL_CODE)
    if digest != _EXPECTED_DIGEST:
        raise RuntimeError("Device identity mismatch")
    return digest


def nvm_magic():
    return (verify_identity() ^ _NVM_SEED) & 0xFF


def apply_usb_identity(supervisor_mod):
    supervisor_mod.set_usb_identification(
        manufacturer=USB_MANUFACTURER,
        product=USB_PRODUCT,
    )
