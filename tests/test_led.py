"""Spoken LED colors and the ledd client, with a fake ledd. No hardware."""

import socket
import threading

import pytest

from rover_voice.led import COLORS, INTENT_COLORS, LedClient, intent_color, parse_led


@pytest.mark.parametrize(
    "text, expected",
    [
        ("blue", "blue"),
        ("Red.", "red"),
        ("make the LEDs green", "green"),
        ("turn the lights blue please", "blue"),
        ("set the led strip to red", "red"),
        ("change the color to green", "green"),
        ("lights off", "off"),
        ("turn off the LEDs", "off"),
        ("make the light read", "red"),  # Whisper mishearing
        ("yellow", "yellow"),
        ("make the lights purple", "purple"),
        ("set the strip to orange", "orange"),
        ("turn the led white", "white"),
        ("cyan", "cyan"),
        ("pink", "pink"),
        ("auto", "blue"),
        ("autonomous mode", "blue"),
        ("go autonomous", "blue"),
        ("violet", "purple"),
    ],
)
def test_led_requests(text, expected):
    assert parse_led(text)[0] == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "hello there",
        "make the lights red and blue",  # two colors: do nothing
        "the sky is blue and the grass is green",
        "follow me to the blue chair",  # a rover command wins
        "I read a book about the blue whale yesterday",
    ],
)
def test_not_led_requests(text):
    assert parse_led(text) is None


def test_rover_commands_have_colors():
    assert intent_color("STAY")[0] == "red"
    assert intent_color("follow")[0] == "green"
    assert set(INTENT_COLORS) == {"FOLLOW", "STAY", "FETCH", "COME", "GIVE"}
    assert all(name in COLORS for name in INTENT_COLORS.values())
    assert intent_color("DANCE") is None


def test_rgb_values():
    assert parse_led("blue")[1] == (0, 0, 255)
    assert parse_led("lights off")[1] == (0, 0, 0)


def _fake_ledd(replies_after: int = 0):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    seen: list[str] = []

    def serve():
        dropped = 0
        while True:
            try:
                data, addr = sock.recvfrom(512)
            except OSError:
                return
            if dropped < replies_after:
                dropped += 1
                continue
            seq, _, command = data.decode().partition(" ")
            seen.append(command)
            sock.sendto(f"{seq} ok".encode(), addr)

    threading.Thread(target=serve, daemon=True).start()
    return sock, seen


def test_client_sends_fill_and_remembers_host():
    sock, seen = _fake_ledd()
    client = LedClient(["127.0.0.1"], port=sock.getsockname()[1], timeout=0.5)
    assert client.fill((0, 0, 255))
    assert seen == ["fill 0 0 255"]
    assert client.host == "127.0.0.1"
    sock.close()


def test_client_retries_a_dropped_packet():
    sock, seen = _fake_ledd(replies_after=1)
    client = LedClient(["127.0.0.1"], port=sock.getsockname()[1], timeout=0.3)
    assert client.fill((255, 0, 0))
    sock.close()


def test_client_reports_failure_and_falls_back_to_next_host():
    sock, seen = _fake_ledd()
    port = sock.getsockname()[1]
    client = LedClient(["203.0.113.1", "127.0.0.1"], port=port, timeout=0.2)
    assert client.fill((0, 255, 0))
    assert client.host == "127.0.0.1"
    sock.close()
    assert not LedClient(["127.0.0.1"], port=port, timeout=0.2).fill((0, 0, 0))


def test_otto_is_auto():
    assert parse_led("otto")[0] == "blue"


def test_repeat_filter_skips_the_final_after_a_partial():
    from rover_voice.led import RepeatFilter

    repeats = RepeatFilter(window_s=1.0)
    assert not repeats.is_repeat("blue", 10.0)
    repeats.sent("blue", 10.0)
    assert repeats.is_repeat("blue", 10.4)  # the final transcript of the same word
    assert not repeats.is_repeat("red", 10.4)  # a different color goes through
    assert not repeats.is_repeat("blue", 11.2)  # said again later


def test_repeat_filter_only_remembers_successful_sends():
    from rover_voice.led import RepeatFilter

    repeats = RepeatFilter()
    assert not repeats.is_repeat("blue", 5.0)  # nothing recorded: a lost packet is retried
    assert not repeats.is_repeat("blue", 5.1)
