"""The health page of an NVMe disk and ipmitool's answers. The figures are those that study/a7-system.md read on both
PCs; the page is put together here byte by byte, the lines have ipmitool 1.8's form with girni's names."""


def page(warning=0, spare=100, used=17, media=0) -> bytes:
    """512 bytes of log 2: byte 0, 3, 5 and 160 to 175 are what the topic shows; the rest is other people's figures."""
    out = bytearray(b"\xee" * 512)
    out[0], out[3], out[5] = warning, spare, used
    out[160:176] = media.to_bytes(16, "little")
    return bytes(out)


POWER = """
    Instantaneous power reading:                   510 Watts
    Minimum during sampling period:                 84 Watts
    Maximum during sampling period:               1310 Watts
    Average power reading over sample period:      301 Watts
    IPMI timestamp:                           Tue Dec 23 01:40:12 2026
    Sampling period:                          00000001 Seconds.
    Power reading state is:                   activated
"""
FANS = """CPU_FAN1         | 40h | ok  | 29.1 | 1540 RPM
FRNT_FAN1        | 41h | ok  | 29.2 | 3360 RPM
FRNT_FAN2        | 42h | ns  | 29.3 | No Reading
SYS_FAN5         | 45h | ns  | 29.4 | Disabled
"""
TEMPS = """CPU1 Temperature | 31h | ok  |  3.1 | 45 degrees C
TR1 Temperature  | 32h | ns  |  7.1 | No Reading
VCORE | 33h | ok  |  7.2 | Transition to OK
"""
ANSWERS = [
    {"argv": ["ipmitool", "dcmi", "power", "reading"], "out": POWER},
    {"argv": ["ipmitool", "sdr", "type", "Fan"], "out": FANS},
    {"argv": ["ipmitool", "sdr", "type", "Temperature"], "out": TEMPS},
]
