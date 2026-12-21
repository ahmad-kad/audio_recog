"""Spoken LED colors for the Pi Zero strip (ledd, UDP 7777).

Deterministic like the command parser: a color word alone ("blue") or with an
LED word ("make the lights red") sets the color; mixed colors set nothing.
No ROS here, so the mapping is tested without it.

    python -m rover_voice.led "make the led blue"      # send to the Pi
    python -m rover_voice.led --dry-run "turn the lights off"
"""

import os
import re
import socket
import sys

COLORS: dict[str, tuple[int, int, int]] = {
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 200, 0),
    "orange": (255, 80, 0),
    "purple": (140, 0, 255),
    "pink": (255, 40, 120),
    "cyan": (0, 220, 255),
    "white": (255, 255, 255),
}
# What the strip shows when a rover command is accepted (editable in one place).
INTENT_COLORS: dict[str, str] = {
    "STAY": "red",  # includes "stop"
    "FOLLOW": "green",
    "COME": "cyan",
    "FETCH": "orange",
    "GIVE": "purple",
}
# Spoken words that mean a color (the autonomy mode is blue).
_WORD_COLORS = {
    "auto": "blue",
    "otto": "blue",  # Whisper's usual mishearing of "auto"
    "autonomous": "blue",
    "autonomy": "blue",
    "violet": "purple",
    "magenta": "pink",
}
OFF = (0, 0, 0)
# Whisper's usual mishearings of the color words.
_ALIASES = {"read": "red", "bloo": "blue", "blew": "blue", "greene": "green", "yello": "yellow"}
_LED_WORDS = {"led", "leds", "light", "lights", "strip", "lamp", "color", "colour"}
_VERBS = {"make", "turn", "set", "change", "switch", "go", "show", "paint"}
_OFF_WORDS = {"off", "dark"}
_STOP_WORDS = {"follow", "stay", "stop", "come", "fetch", "give"}


def intent_color(intent: str) -> tuple[str, tuple[int, int, int]] | None:
    """Color for an accepted rover command (FOLLOW, STAY, FETCH, COME, GIVE)."""
    name = INTENT_COLORS.get(intent.upper())
    return (name, COLORS[name]) if name else None


def parse_led(text: str) -> tuple[str, tuple[int, int, int]] | None:
    """Return (name, rgb) for an LED request, or None for anything else."""
    words = re.findall(r"[a-z']+", text.lower().replace("-", " "))
    if not words or _STOP_WORDS & set(words):
        return None
    words = [_ALIASES.get(w, w) for w in words]
    words = [_WORD_COLORS.get(w, w) for w in words]
    colors = {w for w in words if w in COLORS}
    has_led_word = bool(_LED_WORDS & set(words))
    if _OFF_WORDS & set(words) and has_led_word and not colors:
        return "off", OFF
    if len(colors) != 1:
        return None
    # A bare color (up to two words, "blue" / "blue please") or an LED request.
    if has_led_word or len(words) <= 2 or (_VERBS & set(words) and len(words) <= 6):
        name = next(iter(colors))
        return name, COLORS[name]
    return None


class RepeatFilter:
    """Skip the same color sent again within a short window.

    A color heard in a partial transcript is sent at once; the final transcript
    of the same word arrives a moment later and must not send it twice. Only a
    send that succeeded is remembered, so a lost packet can be retried.
    """

    def __init__(self, window_s: float = 1.2) -> None:
        self.window_s = window_s
        self._name: str | None = None
        self._at = 0.0

    def is_repeat(self, name: str, now: float) -> bool:
        return name == self._name and now - self._at < self.window_s

    def sent(self, name: str, now: float) -> None:
        self._name, self._at = name, now


class LedClient:
    """One UDP datagram per command; ledd answers after the strip updates."""

    def __init__(self, hosts: list[str], port: int = 7777, timeout: float = 0.6):
        self.hosts, self.port, self.timeout = hosts, port, timeout
        self._seq = 0
        self.host: str | None = None

    def _ask(self, host: str, command: str) -> bool:
        self._seq += 1
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(self.timeout)
            try:
                sock.sendto(f"{self._seq} {command}".encode(), (host, self.port))
                reply = sock.recv(512).decode()
            except OSError:  # includes timeouts and unresolvable names
                return False
        return reply.startswith(f"{self._seq} ok")

    def send(self, command: str) -> bool:
        """Try the last host that worked, then the others."""
        order = ([self.host] if self.host else []) + [h for h in self.hosts if h != self.host]
        for host in order:
            for _ in range(2):  # UDP over Wi-Fi drops packets
                if self._ask(host, command):
                    self.host = host
                    return True
        self.host = None
        return False

    def fill(self, rgb: tuple[int, int, int]) -> bool:
        return self.send("fill %d %d %d" % rgb)


def default_hosts() -> list[str]:
    env = os.environ.get("LED_HOST")
    return [h for h in (env or "10.77.0.2,durian.local").split(",") if h]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in args
    text = " ".join(a for a in args if a != "--dry-run")
    result = parse_led(text)
    if result is None:
        print(f"not an LED request: {text!r}")
        return 2
    name, rgb = result
    print(f"{name}: {rgb}")
    if dry:
        return 0
    ok = LedClient(default_hosts()).fill(rgb)
    print("sent" if ok else "no answer from ledd (hosts: %s)" % ", ".join(default_hosts()))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
