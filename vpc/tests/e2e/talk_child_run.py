"""The program of one conversation (`vpc/talk/main.py`) in the end-to-end test: the real one, without the look-up of
the STUN server on a real network. The two ends of the direct line are on this machine."""
import os
import sys

sys.path[0] = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from vpc.talk import main  # noqa: E402

if sys.argv[1:] != ["--parts"]:
    from vpc.screen import rtc
    rtc.number_of = lambda name: None

main.main()
