"""His voice out of what the microphone of the PC hears (SPEC talk 5.6): echo and noise removal by libspeexdsp through
ctypes, then the hold-back of what is left of the echo. No `gi`, so the agent's Python can run it."""
import array
import collections
import ctypes
import math
import operator

RATE, SAMPLES = 16000, 320      # one frame of 20 ms
FRAME = SAMPLES * 2             # its bytes
TAIL = 4096                     # samples of echo that the canceller reaches back: 256 ms
# request numbers of speex_echo.h and speex_preprocess.h
ECHO_RATE = 24
DENOISE, AGC, AGC_TARGET, ECHO_STATE = 0, 2, 6, 24
TARGET = 24000                  # with the library's own 8000 a normal voice comes out 9 dB lower


def level(samples: array.array) -> float:
    return math.sqrt(sum(map(operator.mul, samples, samples)) / len(samples))


class HoldBack:
    """What the canceller leaves of the echo, held back only as strongly as there really is an echo: a headset gives
    none, so there nothing is held back and a quiet room stays heard."""

    def __init__(self):
        self._hold, self._factor, self._loud, self._lost = 0.0, 1.0, False, 0
        self._open: collections.deque = collections.deque()     # [level of played, loudest at the mic since, frames]
        self._ratios: collections.deque = collections.deque(maxlen=150)

    def lost(self) -> None:
        """A piece of the microphone's sound may be missing: the echo has moved off what the canceller learned. For the
        two seconds in which it learns anew, what it puts out proves no voice."""
        self._lost = 100

    def __call__(self, mic: array.array, played: array.array, clean: array.array) -> array.array:
        heard, said, left = level(mic), level(played), level(clean)
        self._hold = max(said, 0.95 * self._hold)
        if said > 500:
            self._open.append([said, 0.0, 0])
        for one in self._open:
            one[1], one[2] = max(one[1], heard), one[2] + 1
        while self._open and self._open[0][2] >= 14:            # its echo has had 280 ms to arrive
            of, loudest, _ = self._open.popleft()
            self._ratios.append(loudest / of)
        echo = min(self._ratios, default=1.0)
        echoes = self._hold > 200 and echo >= 0.05
        loud = left >= min(0.5, 1.25 * echo) * self._hold
        # More comes out than the microphone heard: the canceller has lost the echo (a pure tone, a lost piece of sound)
        # and adds to it, or the level control raises its rest. That proves no voice, so for 280 ms from then on a voice
        # has to make the microphone louder than the echo alone can.
        self._lost = max(14 if left > 1.25 * heard else 0, self._lost - 1)
        if self._lost and heard < 1.25 * echo * max((one[0] for one in self._open), default=0.0):
            loud = False
        # One loud frame alone is where a tone sets in, of which the canceller leaves most: it changes nothing.
        once, self._loud = echoes and loud and not self._loud, loud
        if not once:
            target = 0.1 if echoes and not loud else 1.0
            self._factor += (target - self._factor) * (0.5 if target > self._factor else 0.3)
        if self._factor > 0.999:
            return clean
        return array.array("h", [int(one * self._factor) for one in clean])


def _library():
    lib, pointer, number = ctypes.CDLL("libspeexdsp.so.1"), ctypes.c_void_p, ctypes.c_int
    frame = ctypes.c_char_p
    for name, answers, takes in (
            ("speex_echo_state_init", pointer, [number, number]),
            ("speex_echo_ctl", number, [pointer, number, pointer]),
            ("speex_echo_cancellation", None, [pointer, frame, frame, frame]),
            ("speex_echo_state_destroy", None, [pointer]),
            ("speex_preprocess_state_init", pointer, [number, number]),
            ("speex_preprocess_ctl", number, [pointer, number, pointer]),
            ("speex_preprocess_run", number, [pointer, frame]),
            ("speex_preprocess_state_destroy", None, [pointer])):
        function = getattr(lib, name)
        function.restype, function.argtypes = answers, takes
    return lib


def available() -> bool:
    try:
        _library()
    except (OSError, AttributeError):
        return False
    return True


class Echo:
    """One conversation: the canceller learns the room while it runs."""

    def __init__(self):
        lib = self._lib = _library()
        self._echo = lib.speex_echo_state_init(SAMPLES, TAIL)
        lib.speex_echo_ctl(self._echo, ECHO_RATE, ctypes.byref(ctypes.c_int(RATE)))
        self._clean = lib.speex_preprocess_state_init(SAMPLES, RATE)
        lib.speex_preprocess_ctl(self._clean, ECHO_STATE, self._echo)
        on, target = ctypes.c_int(1), ctypes.c_float(TARGET)
        for request, value in ((DENOISE, on), (AGC, on), (AGC_TARGET, target)):
            lib.speex_preprocess_ctl(self._clean, request, ctypes.byref(value))
        self._held = HoldBack()

    def lost(self) -> None:
        self._held.lost()

    def clean(self, mic: bytes, played: bytes) -> bytes:
        """20 ms of the microphone and what the loudspeaker played then, 320 samples of 16 bit each -> 20 ms to send."""
        if len(mic) != FRAME or len(played) != FRAME:
            raise ValueError("a frame has 640 bytes")       # the library would read beyond a shorter one
        if self._echo is None:
            return bytes(FRAME)
        out = ctypes.create_string_buffer(FRAME)
        self._lib.speex_echo_cancellation(self._echo, mic, played, out)
        self._lib.speex_preprocess_run(self._clean, out)
        return self._held(array.array("h", mic), array.array("h", played), array.array("h", out.raw)).tobytes()

    def close(self) -> None:
        if self._echo is not None:
            self._lib.speex_preprocess_state_destroy(self._clean)
            self._lib.speex_echo_state_destroy(self._echo)
            self._echo = self._clean = None
