"""Stands in for the watching helper in one test: it answers as watch.py does, then changes the pointer speed 200 times
in two seconds and says each change, as dconf does. Run with the private keyfile of the test."""
import json
import sys
import time

from gi.repository import Gio

SCHEMA, KEY = "org.gnome.desktop.peripherals.mouse", "speed"

asked = json.loads(sys.stdin.readline())
print(json.dumps({"watching": asked["seq"]}), flush=True)
time.sleep(1.5)                             # the first reading of the page is over
settings = Gio.Settings.new(SCHEMA)
for number in range(200):
    settings.set_double(KEY, -1.0 + number * 0.01)
    Gio.Settings.sync()
    print(json.dumps({"changed": [SCHEMA, KEY, None]}), flush=True)
    time.sleep(0.01)
sys.stdin.read()                            # until the listener lets go
