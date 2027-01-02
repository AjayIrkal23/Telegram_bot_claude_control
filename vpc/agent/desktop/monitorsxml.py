"""A kept layout also holds after the next login: Mutter reads `monitors.xml` then. The configurations for other sets of
monitors stay as they are; the file is written beside, renamed over the old one, and that one is kept."""
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ..context import VpcError
from .displays import modes

_ROTATION = ("normal", "left", "upside_down", "right")          # Mutter's transform 0-3; 4-7 are the same, flipped


def _spec(spec) -> ET.Element:
    found = ET.Element("monitorspec")
    for name, value in zip(("connector", "vendor", "product", "serial"), spec):
        ET.SubElement(found, name).text = value
    return found


def _text(parent, name: str, value) -> ET.Element:
    found = ET.SubElement(parent, name)
    found.text = str(value)
    return found


def _configuration(data, layout: list[dict]) -> ET.Element:
    specs = {spec[0]: spec for spec, _, _ in data[1]}
    known = modes(data)
    top = ET.Element("configuration")
    used = set()
    for place in layout:
        logical = ET.SubElement(top, "logicalmonitor")
        _text(logical, "x", place["x"])
        _text(logical, "y", place["y"])
        scale = place["scale"]
        _text(logical, "scale", int(scale) if float(scale).is_integer() else scale)
        if place["primary"]:
            _text(logical, "primary", "yes")
        if place["transform"]:
            turned = ET.SubElement(logical, "transform")
            _text(turned, "rotation", _ROTATION[place["transform"] % 4])
            _text(turned, "flipped", "yes" if place["transform"] >= 4 else "no")
        for member in place["monitors"]:
            monitor = ET.SubElement(logical, "monitor")
            monitor.append(_spec(specs[member["connector"]]))
            mode = known[member["connector"]][member["mode"]]
            if mode["hz"] <= 0:                     # Mutter then refuses the whole file, the other layouts with it
                raise VpcError("failed", "GNOME cannot save a layout of a monitor without a refresh rate. "
                                         "It holds until the next login.")
            chosen = ET.SubElement(monitor, "mode")
            _text(chosen, "width", mode["w"])
            _text(chosen, "height", mode["h"])
            _text(chosen, "rate", f"{mode['hz']:.3f}")
            used.add(member["connector"])
    off = [spec for name, spec in specs.items() if name not in used]
    if off:
        disabled = ET.SubElement(top, "disabled")
        for spec in off:
            disabled.append(_spec(spec))
    return top


def _monitors_of(configuration: ET.Element) -> set:
    """Which monitors it is for: by vendor, product and serial, never by the connector."""
    return {tuple((spec.findtext(name) or "") for name in ("vendor", "product", "serial"))
            for spec in configuration.iter("monitorspec")}


def write(config_dir: str, data, layout: list[dict]) -> None:
    path = Path(config_dir, "monitors.xml")
    new = _configuration(data, layout)
    try:
        root = ET.fromstring(path.read_bytes()) if path.exists() else ET.Element("monitors", version="2")
    except (OSError, ET.ParseError):
        raise VpcError("failed", "monitors.xml cannot be read. The layout holds until the next login.") from None
    for old in [one for one in root.findall("configuration") if _monitors_of(one) == _monitors_of(new)]:
        root.remove(old)
    root.append(new)
    ET.indent(root)
    os.makedirs(config_dir, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name("monitors.xml.vpc-old"))
    fd, beside = tempfile.mkstemp(dir=config_dir, prefix=".monitors-")
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(ET.tostring(root) + b"\n")
            file.flush()
            os.fsync(file.fileno())
        os.chmod(beside, 0o644)
        os.replace(beside, path)
    except BaseException:
        os.unlink(beside)
        raise
