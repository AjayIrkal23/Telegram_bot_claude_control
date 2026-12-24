"""`GetCurrentState` of Mutter as busctl prints it. mercy's is recorded (GNOME 50.1, three monitors, layout in logical
pixels); the serials are invented. girni's is put together from what was seen there on 23 December (GNOME 42, X11, a
monitor at DP-3 and a board VGA that is connected and off, layout in physical pixels)."""

SCALES = [1.0, 1.25, 1.3333333730697632, 1.5, 1.6666666269302368, 2.0]


def _v(kind, data):
    return {"type": kind, "data": data}


def _mode(w, h, hz, scales, current=False, preferred=False):
    flags = {name: _v("b", True) for name, on in (("is-current", current), ("is-preferred", preferred)) if on}
    return [f"{w}x{h}@{hz:.3f}", w, h, float(hz), 1.0, scales, flags]


def _monitor(spec, modes, name):
    return [spec, modes, {"display-name": _v("s", name), "is-builtin": _v("b", False)}]


def mercy():
    specs = [["DP-4", "SAM", "LS24C33xG", "SN-MIDDLE"], ["HDMI-2", "GSM", "LG IPS FULLHD", "SN-RIGHT"],
             ["HDMI-3", "TCL", "CRSM24FMDA029", "            "]]
    monitors = [_monitor(spec, [_mode(1920, 1080, 100.0, SCALES, preferred=True),
                                _mode(1920, 1080, 60.0, SCALES, current=True), _mode(1280, 720, 60.0, [1.0])], name)
                for spec, name in zip(specs, ('Samsung 24"', 'LG Electronics 24"', 'TCL 24"'))]
    logical = [[1920, 0, 1.0, 0, True, [specs[0]], {}], [3840, 0, 1.0, 0, False, [specs[1]], {}],
               [0, 0, 1.0, 0, False, [specs[2]], {}]]
    return [1, monitors, logical, {"layout-mode": _v("u", 1)}]


def girni():
    specs = [["DP-3", "SAM", "S24", "SN-DESK"], ["VGA-4-1", "unknown", "unknown", "unknown"]]
    monitors = [_monitor(specs[0], [_mode(1920, 1080, 60.0, [1.0, 2.0], current=True, preferred=True),
                                    _mode(1280, 720, 60.0, [1.0])], 'Samsung 24"'),
                _monitor(specs[1], [_mode(1024, 768, 60.0, [1.0], preferred=True)], "VGA")]
    return [3, monitors, [[0, 0, 1.0, 0, True, [specs[0]], {}]], {"layout-mode": _v("u", 2)}]


def applied(state, args):
    """What Mutter holds after `ApplyMonitorsConfig` with these arguments, as busctl took them."""
    serial, method, count, *rest = args[:-1]
    assert int(serial) == state[0], "a stale serial is refused by Mutter"
    specs = {one[0][0]: one[0] for one in state[1]}
    logical, current = [], {}
    for _ in range(int(count)):
        x, y, scale, transform, primary, members, *rest = rest
        names = []
        for _ in range(int(members)):
            connector, mode, props, *rest = rest
            assert props == "0"
            names.append(specs[connector])
            current[connector] = mode
        logical.append([int(x), int(y), float(scale), int(transform), primary == "true", names, {}])
    assert not rest
    if int(method) == 0:
        return state
    monitors = [[spec, [[*m[:6], ({"is-current": _v("b", True)} if current.get(spec[0]) == m[0] else {})]
                        for m in modes], about] for spec, modes, about in state[1]]
    return [state[0] + 1, monitors, logical, state[3]]
