"""Speech recognition on another process, for the Jetson's GPU.

The voice node runs in a Python 3.12 / ROS Jazzy image that cannot use the
Jetson's CUDA. A small service (gpu/whisper_server.py) runs Whisper on the GPU in
a JetPack image, and this backend sends it audio over TCP on localhost.
If the service is down, it falls back to the local CPU backend so listening continues.

Frame: request  'W', u32 sample count, float32 samples (16 kHz mono)
       reply    u32 byte length, UTF-8 text     (length 0xFFFFFFFF = server error)
       request  'P' -> reply 'P'  (ping)
"""

import logging
import socket
import struct
import threading

import numpy as np

from rover_voice.asr.base import prepare_audio, warmup_tone
from rover_voice.config import SAMPLE_RATE
from rover_voice.errors import ModelLoadError

log = logging.getLogger(__name__)
DEFAULT_ADDRESS = "127.0.0.1:8766"
ERROR_LENGTH = 0xFFFFFFFF
RETRY_AFTER_S = 5.0


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    chunks = []
    while n:
        chunk = sock.recv(n)
        if not chunk:
            raise ConnectionError("connection closed")
        chunks.append(chunk)
        n -= len(chunk)
    return b"".join(chunks)


class RemoteASR:
    def __init__(self, address: str = DEFAULT_ADDRESS, fallback=None, timeout: float = 5.0) -> None:
        host, _, port = address.rpartition(":")
        self.address = (host or "127.0.0.1", int(port))
        self.model_id = f"remote:{address}"
        self._fallback = fallback  # callable returning an ASRBackend, built lazily
        self._fallback_asr = None
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._down_until = 0.0

    def _connect(self) -> socket.socket:
        sock = socket.create_connection(self.address, timeout=self._timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return sock

    def _ask(self, samples: np.ndarray) -> str:
        payload = b"W" + struct.pack("<I", samples.size) + samples.tobytes()
        for attempt in range(2):  # one retry on a stale connection
            try:
                if self._sock is None:
                    self._sock = self._connect()
                self._sock.sendall(payload)
                (length,) = struct.unpack("<I", _recv_exact(self._sock, 4))
                if length == ERROR_LENGTH:
                    raise RuntimeError("server error")
                return _recv_exact(self._sock, length).decode("utf-8")
            except (OSError, ConnectionError):
                if self._sock is not None:
                    self._sock.close()
                self._sock = None
                if attempt:
                    raise
        raise ConnectionError("unreachable")

    def _local(self):
        if self._fallback_asr is None and self._fallback is not None:
            self._fallback_asr = self._fallback()
        return self._fallback_asr

    def warmup(self) -> None:
        try:
            self.transcribe(warmup_tone(), SAMPLE_RATE)
        except ModelLoadError:
            raise
        local = self._local()
        if local is not None:
            local.warmup()  # so a GPU outage does not stall the first command

    def transcribe(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> str:
        if sample_rate != SAMPLE_RATE:
            raise ValueError(f"Expected {SAMPLE_RATE} Hz audio, got {sample_rate}")
        samples = prepare_audio(audio)
        if samples.size == 0:
            return ""
        import time

        with self._lock:
            if time.monotonic() >= self._down_until:
                try:
                    return self._ask(samples).strip()
                except (OSError, ConnectionError, RuntimeError) as exc:
                    self._down_until = time.monotonic() + RETRY_AFTER_S
                    log.warning("GPU speech service unavailable (%s); using the CPU for %.0f s",
                                exc, RETRY_AFTER_S)
        local = self._local()
        if local is None:
            raise ModelLoadError("GPU speech service is down and no CPU fallback is set.")
        return local.transcribe(samples, sample_rate)
