"""`KeyboardEvent.code` → key code of the Linux kernel (evdev, linux/input-event-codes.h). X11 adds 8. The code names
the place of a key, so the layout of the PC decides which letter it gives."""

_ROWS = {                                       # code of the first key: keys that follow one another
    1: "Escape",
    2: "Digit1 Digit2 Digit3 Digit4 Digit5 Digit6 Digit7 Digit8 Digit9 Digit0 Minus Equal Backspace Tab",
    16: "KeyQ KeyW KeyE KeyR KeyT KeyY KeyU KeyI KeyO KeyP BracketLeft BracketRight Enter ControlLeft",
    30: "KeyA KeyS KeyD KeyF KeyG KeyH KeyJ KeyK KeyL Semicolon Quote Backquote ShiftLeft Backslash",
    44: "KeyZ KeyX KeyC KeyV KeyB KeyN KeyM Comma Period Slash ShiftRight NumpadMultiply AltLeft Space CapsLock",
    59: "F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 NumLock ScrollLock",
    71: "Numpad7 Numpad8 Numpad9 NumpadSubtract Numpad4 Numpad5 Numpad6 NumpadAdd Numpad1 Numpad2 Numpad3 Numpad0 "
        "NumpadDecimal",
    85: "Lang5 IntlBackslash F11 F12 IntlRo Lang3 Lang4 Convert KanaMode NonConvert",
    96: "NumpadEnter ControlRight NumpadDivide PrintScreen AltRight",
    102: "Home ArrowUp PageUp ArrowLeft ArrowRight End ArrowDown PageDown Insert Delete",
    113: "AudioVolumeMute AudioVolumeDown AudioVolumeUp Power NumpadEqual",
    119: "Pause",
    121: "NumpadComma Lang1 Lang2 IntlYen MetaLeft MetaRight ContextMenu BrowserStop Again Props Undo Select Copy Open "
         "Paste Find Cut Help",
    140: "LaunchApp2",
    142: "Sleep WakeUp LaunchApp1",
    150: "LaunchBrowser",
    155: "LaunchMail BrowserFavorites",
    158: "BrowserBack BrowserForward",
    161: "Eject",
    163: "MediaTrackNext MediaPlayPause MediaTrackPrevious MediaStop MediaRecord MediaRewind",
    171: "MediaSelect BrowserHome BrowserRefresh",
    179: "NumpadParenLeft NumpadParenRight",
    183: "F13 F14 F15 F16 F17 F18 F19 F20 F21 F22 F23 F24",
    207: "MediaPlay MediaFastForward",
    217: "BrowserSearch",
    224: "BrightnessDown BrightnessUp",
}
EVDEV = {name: first + place for first, names in _ROWS.items() for place, name in enumerate(names.split())}
EVDEV |= {"OSLeft": 125, "OSRight": 126, "VolumeMute": 113, "VolumeDown": 114, "VolumeUp": 115, "MediaPause": 201,
          "LaunchMediaPlayer": 171}             # names of older browsers

MODIFIERS = frozenset(EVDEV[name] for name in ("ControlLeft", "ControlRight", "ShiftLeft", "ShiftRight", "AltLeft",
                                               "AltRight", "MetaLeft", "MetaRight"))
CONTROL = frozenset((EVDEV["ControlLeft"], EVDEV["ControlRight"]))
ALT = frozenset((EVDEV["AltLeft"], EVDEV["AltRight"]))
FUNCTION = frozenset(EVDEV[f"F{number}"] for number in range(1, 13))
# Never as a key: they would take the PC off the net without the question and the PIN of the actions power.*
REFUSED = frozenset((EVDEV["Power"], EVDEV["Sleep"]))
