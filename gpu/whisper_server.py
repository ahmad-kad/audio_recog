#!/usr/bin/env python3
"""Whisper on the Jetson GPU, served over TCP on localhost (see rover_voice/asr/remote.py).

Runs in gpu/Dockerfile (JetPack base, CTranslate2 built with CUDA). One model stays
loaded; requests are decoded one at a time.

  WHISPER_MODEL   model id or local folder (default base.en)
  WHISPER_COMPUTE float16 | int8_float16 | int8   (default float16)
  WHISPER_PORT    default 8766
"""

import os
import socket
import socketserver
import struct
import sys
import threading
import time

import numpy as np
from faster_whisper import WhisperModel

MODEL = os.environ.get("WHISPER_MODEL", "base.en")
COMPUTE = os.environ.get("WHISPER_COMPUTE", "float16")
PORT = int(os.environ.get("WHISPER_PORT", "8766"))
ERROR_LENGTH = 0xFFFFFFFF
LOCK = threading.Lock()

print(f"loading {MODEL} ({COMPUTE}) on cuda", flush=True)
model = WhisperModel(MODEL, device="cuda", compute_type=COMPUTE)


def transcribe(samples: np.ndarray) -> str:
    segments, _ = model.transcribe(
        samples, language="en", beam_size=1, temperature=0.0,
        condition_on_previous_text=False, without_timestamps=True,
        max_new_tokens=24,  # commands are short; stops a noise clip from looping
    )
    return " ".join(s.text.strip() for s in segments).strip()


# Load kernels now, so the first spoken command is not slow.
tone = (0.05 * np.sin(2 * np.pi * 220 * np.arange(16000) / 16000)).astype(np.float32)
for _ in range(3):
    started = time.perf_counter()
    transcribe(tone)
print(f"ready; warm decode of 1 s audio took {(time.perf_counter() - started) * 1000:.0f} ms", flush=True)


def recv_exact(sock: socket.socket, n: int) -> bytes:
    chunks = []
    while n:
        chunk = sock.recv(n)
        if not chunk:
            raise ConnectionError
        chunks.append(chunk)
        n -= len(chunk)
    return b"".join(chunks)


class Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        sock = self.request
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            while True:
                kind = recv_exact(sock, 1)
                if kind == b"P":
                    sock.sendall(b"P")
                    continue
                if kind != b"W":
                    return
                (count,) = struct.unpack("<I", recv_exact(sock, 4))
                samples = np.frombuffer(recv_exact(sock, count * 4), dtype=np.float32)
                try:
                    with LOCK:
                        started = time.perf_counter()
                        text = transcribe(samples).encode("utf-8")
                        ms = (time.perf_counter() - started) * 1000
                    print(f"{count / 16000:.2f}s audio -> {ms:.0f} ms: {text.decode()!r}", flush=True)
                    sock.sendall(struct.pack("<I", len(text)) + text)
                except Exception as exc:  # keep serving
                    print(f"decode failed: {exc}", file=sys.stderr, flush=True)
                    sock.sendall(struct.pack("<I", ERROR_LENGTH))
        except (ConnectionError, OSError):
            return


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("127.0.0.1", PORT), Handler) as server:
        print(f"listening on 127.0.0.1:{PORT}", flush=True)
        server.serve_forever()
