"""Sets the Pi's LED strip from spoken color requests.

Listens to the voice node's `utterance` topic (every transcript), so it works
beside the five rover commands without changing them.
"""

import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from rover_voice.led import LedClient, RepeatFilter, default_hosts, intent_color, parse_led
from rover_voice_msgs.msg import Utterance, VoiceCommand


class LedNode(Node):
    def __init__(self) -> None:
        super().__init__("rover_voice_led")
        hosts = self.declare_parameter("led_hosts", default_hosts()).value
        self.client = LedClient(list(hosts))
        self.repeats = RepeatFilter()
        self.create_subscription(Utterance, "/rover_voice/utterance", self._on_utterance, 10)
        # Partial transcripts, so a color word fires while the sentence is still open.
        self.create_subscription(
            String, "/rover_voice/partial", self._on_partial,
            QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT),
        )
        self.create_subscription(VoiceCommand, "/rover_voice/command", self._on_command, 10)
        self.status_pub = self.create_publisher(String, "~/status", 10)
        self.get_logger().info(f"LED hosts: {', '.join(hosts)}")

    def _on_utterance(self, msg: Utterance) -> None:
        self._show(parse_led(msg.text))

    def _on_partial(self, msg: String) -> None:
        self._show(parse_led(msg.data), label="partial")

    def _on_command(self, msg: VoiceCommand) -> None:
        """A rover command sets its color as soon as it is accepted."""
        self._show(intent_color(msg.intent), label=msg.intent.lower())

    def _show(self, result, label: str | None = None) -> None:
        if result is None:
            return
        name, rgb = result
        if self.repeats.is_repeat(name, time.monotonic()):
            return
        ok = self.client.fill(rgb)
        if ok:
            self.repeats.sent(name, time.monotonic())
        what = f"{label} -> {name}" if label else name
        text = f"led {what}: {'ok via ' + str(self.client.host) if ok else 'ledd did not answer'}"
        # Two call sites: rclpy rejects one site that logs at different severities.
        if ok:
            self.get_logger().info(text)
        else:
            self.get_logger().warning(text)
        self.status_pub.publish(String(data=text))


def main() -> None:
    rclpy.init()
    node = LedNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
