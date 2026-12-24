"""Which encoders to try on this PC, best first (contracts 14.2). What is there is found out by asking GStreamer, never
by the name of a PC: an NVIDIA card that is awake, a graphics chip through VA, then the processor. Measured on mercy
from a key press to the picture in Chrome: 30 ms with the card, 41 with the chip of its processor."""
import glob
import os
import re
import subprocess
from dataclasses import dataclass

THREADS = min(4, max(1, (os.cpu_count() or 2) // 2))
H264 = "video/x-h264,stream-format=byte-stream,alignment=au"
WIDEST = 4096                                   # for H.264 on every card
WEAK = 1000                                     # kbit/s
STILLS, STILL_WIDTH = 10, 1280                  # whole JPEG pictures: so many a second, so wide

# bilinear2: the plain one leaves out pixels when it makes the picture smaller, and small text falls apart
_CONVERT = (f"videoconvert n-threads={THREADS} ! videoscale method=bilinear2 n-threads={THREADS} ! "
            "video/x-raw,width={w},height={h}")


@dataclass(frozen=True)
class Recipe:
    chain: str                                  # between appsrc and appsink; {kbit}, {w}, {h} are filled in
    factor: int = 1                             # of the bit rate property on kbit/s
    bits: str = "bitrate"                       # its name
    turns: bool = True                          # each picture builds on the one before
    smooth: bool = True                         # another bit rate costs no key frame


def awake(paths: str = "/sys/bus/pci/drivers/nvidia/*/power/runtime_status") -> bool:
    """A laptop lets its NVIDIA card sleep, and waking it takes a second and the battery. Reading this wakes nothing."""
    states = []
    for path in glob.glob(paths):
        with open(path, encoding="ascii") as file:
            states.append(file.read().strip())
    return any(state not in ("suspended", "suspending") for state in states)


def idle_cards() -> list[int]:
    """NVIDIA cards, the least busy one first, as nvidia-smi counts them. CUDA_DEVICE_ORDER=PCI_BUS_ID makes GStreamer
    count the same way."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=index,utilization.gpu,memory.used",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
        rows = [[int(cell) for cell in line.split(",")] for line in out.splitlines()]
        return [index for index, *_ in sorted(rows, key=lambda row: (row[1] // 10, row[2]))]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def _chips(names: list[str], profile: str) -> list[Recipe]:
    """VA: AMD and Intel. A new bit rate makes it start again with a key frame."""
    found = []
    for name in names:
        if match := re.fullmatch(r"(va(?:renderD\d+)?)h264(?:lp)?enc", name):
            for control in ("rate-control=vbr target-percentage=95", "rate-control=cbr"):
                found.append(Recipe(
                    f"{match[1]}postproc ! video/x-raw(memory:VAMemory),format=NV12,width={{w}},height={{h}},"
                    f"colorimetry=bt709 ! {name} name=enc {control} bitrate={{kbit}} cpb-size={{tenth}} "
                    f"key-int-max=1024 b-frames=0 ref-frames=1 ! {H264},profile={profile}", smooth=False))
    return found


def _cards(names: list[str], profile: str, idle) -> list[Recipe]:
    """NVIDIA. Its key frames come without the head that a decoder needs, so h264parse puts it in."""
    cards = {int(match[1] or 0): name for name in names
             if (match := re.fullmatch(r"nvh264(?:device(\d+))?enc", name))}
    order = [one for one in idle() if one in cards] if len(cards) > 1 else []
    return [Recipe(f"{_CONVERT},format=BGRA ! {cards[number]} name=enc preset=low-latency-hq zerolatency=true "
                   f"rc-mode=cbr bitrate={{kbit}} gop-size=-1 {buffer}! video/x-h264,profile={profile} ! "
                   f"h264parse config-interval=-1 ! {H264}")
            for number in order + sorted(set(cards) - set(order)) for buffer in ("vbv-buffer-size={fifth} ", "")]


def _processor(names: list[str], plain: bool, profile: str) -> list[Recipe]:
    found = []
    if "x264enc" in names:
        found.append(Recipe(
            f"{_CONVERT},format=I420,colorimetry=bt709 ! x264enc name=enc tune=zerolatency speed-preset=superfast "
            f"pass=qual quantizer=20 bitrate={{kbit}} vbv-buf-capacity=200 key-int-max=1800 threads={THREADS} "
            f"option-string=scenecut=0 ! {H264},profile={profile}"))
    if "openh264enc" in names and plain:
        found.append(Recipe(
            f"{_CONVERT},format=I420,colorimetry=bt709 ! openh264enc name=enc usage-type=screen rate-control=bitrate "
            f"bitrate={{kbit}}000 max-bitrate={{kbit}}000 gop-size=1800 complexity=low multi-thread={THREADS} ! "
            f"{H264},profile=constrained-baseline", 1000))
    return found


def recipes(codecs: list[str], names: list[str], kbit: int, idle=idle_cards, awake=awake) -> list[Recipe]:
    """names: the encoders that GStreamer has here; codecs: what the app can show."""
    plain, high = (any(one.startswith(start) for one in codecs) for start in ("avc1.42", "avc1.64"))
    found = []
    if plain or high:
        better = "high" if high else "constrained-baseline"
        chips = _chips(names, "constrained-baseline" if plain else "high")
        cards, processor = _cards(names, better, idle), _processor(names, plain, better)
        if kbit < WEAK:                         # the bit rate changes often, and the processor makes small key frames
            found = processor + cards + chips
        else:
            found = cards + chips + processor if cards and awake() else chips + cards + processor
    if "vp8" in codecs and "vp8enc" in names:
        found.append(Recipe(
            f"{_CONVERT},format=I420,colorimetry=bt709 ! vp8enc name=enc deadline=1 cpu-used=8 lag-in-frames=0 "
            f"threads={THREADS} end-usage=cbr target-bitrate={{kbit}}000 keyframe-max-dist=3000 static-threshold=1",
            1000, "target-bitrate"))
    if "jpeg" in codecs and "jpegenc" in names:
        found.append(Recipe(f"{_CONVERT},format=I420,colorimetry=1:4:0:0 ! jpegenc name=enc quality=70", turns=False))
    return found


def fit(size: tuple, maxw: int) -> tuple:
    """Width and height of the encoded picture: never larger than the monitor, and even."""
    wide = min(size[0], maxw, WIDEST)
    return max(160, wide // 2 * 2), max(64, round(size[1] * wide / size[0]) // 2 * 2)
