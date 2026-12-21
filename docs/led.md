# Spoken LED colors

Say a color and the Pi Zero's LED strip changes. The Jetson sends it to `ledd` on the Pi (UDP 7777, protocol in `~/led/led/README.md` on the Jetson).

| Say | Result |
|---|---|
| "blue", "red", "green" | strip turns that color (a bare color word of up to two words) |
| "make the LEDs blue", "turn the lights red", "set the strip to green" | same |
| "lights off", "turn off the LEDs" | strip off |

Two colors in one sentence, or a rover command word (follow, stay, stop, come, fetch, give), does nothing. Whisper's mishearing "read" counts as red.

- `src/rover_voice/led.py`: the parser (`parse_led`) and the UDP client (`LedClient`). No ROS.
- `ros/rover_voice_ros/.../led_node.py`: listens to `/rover_voice/utterance` and calls the client. It is started by `voice.launch.py` (`led:=false` turns it off) and publishes what it did on `/rover_voice_led/status`.
- **Speed.** The voice node publishes each changed in-progress transcript on `/rover_voice/partial`, and the LED node acts on it, so a color word fires while the sentence is still open. The final transcript of the same word is skipped if the color was just sent (`RepeatFilter`, 1.2 s). The end-of-speech wait is `ROVER_ENDPOINT_SILENCE_S` (default 0.10 s; was 0.18 s). Raise it if words get cut off.
- The Pi is found through `LED_HOST`, a comma-separated list tried in order. Default `10.77.0.2,durian.local`: the USB link, then its name on the network. It remembers the host that answered and retries once, because UDP over Wi-Fi drops packets.

Try it without a microphone:

```bash
PYTHONPATH=src python3 -m rover_voice.led "make the led blue"
PYTHONPATH=src python3 -m rover_voice.led --dry-run "turn the lights off"   # parse only
```
