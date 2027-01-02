"""Ubuntu's packages, by the table of install.md 1 step 2 and contracts 28.6."""
from ..do import Do
from .want import want

ALWAYS = "python3-venv python3-cryptography tmux curl iw git".split()
APP = "lsof ffmpeg poppler-utils rfkill".split()
DESKTOP = ("python3-gi x11-xserver-utils libnotify-bin pulseaudio-utils gstreamer1.0-tools gstreamer1.0-pipewire "
           "gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly "
           "gstreamer1.0-nice gir1.2-gst-plugins-base-1.0 gir1.2-gst-plugins-bad-1.0 gir1.2-gtk-3.0 cups-bsd "
           "cups-client libspeexdsp1").split()
# names that one version of Ubuntu may not have: left out and named in the log
OPTIONAL = ["gstreamer1.0-pipewire", "gstreamer1.0-nice", "gir1.2-wnck-3.0", "ipmitool"]


def names(app: bool, facts: dict) -> list[str]:
    wanted = list(ALWAYS)
    if app:
        wanted += APP
        if facts.get("ipmi"):
            wanted.append("ipmitool")
        if facts.get("desktop") == "gnome":
            wanted += DESKTOP
            if facts.get("ubuntu") in ("22.04", "24.04"):       # they can start either kind of session
                wanted.append("gir1.2-wnck-3.0")
    return wanted


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    wanted = names(w.app, facts)
    return [Do("Installing the packages that are missing", root=True, call="apt",
               args={"names": wanted, "optional": [n for n in OPTIONAL if n in wanted]}, timeout=0,
               back=(Do("Removing the packages that came", root=True, call="apt_gone",
                        args={"names": wanted, "run": True}, timeout=0),))]
