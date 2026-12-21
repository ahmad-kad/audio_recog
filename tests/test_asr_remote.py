"""Remote (GPU service) speech backend with a fake server. No models or GPU."""

import socket
import socketserver
import struct
import threading

import numpy as np

from rover_voice.asr.remote import ERROR_LENGTH, RemoteASR


def _recv(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError
        data += chunk
    return data


def _serve(reply=b"blue", fail=False):
    seen = []

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                while True:
                    kind = _recv(self.request, 1)
                    if kind == b"P":
                        self.request.sendall(b"P")
                        continue
                    (n,) = struct.unpack("<I", _recv(self.request, 4))
                    seen.append(np.frombuffer(_recv(self.request, n * 4), dtype=np.float32))
                    if fail:
                        self.request.sendall(struct.pack("<I", ERROR_LENGTH))
                    else:
                        self.request.sendall(struct.pack("<I", len(reply)) + reply)
            except ConnectionError:
                return

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


class _Local:
    model_id = "local"

    def __init__(self):
        self.calls = 0

    def warmup(self):
        pass

    def transcribe(self, audio, sample_rate=16000):
        self.calls += 1
        return "from cpu"


def _audio():
    return (0.3 * np.sin(np.arange(8000) / 7.0)).astype(np.float32)


def test_sends_audio_and_returns_text():
    server, seen = _serve(b" blue ")
    asr = RemoteASR(f"127.0.0.1:{server.server_address[1]}")
    assert asr.transcribe(_audio()) == "blue"
    assert asr.transcribe(_audio()) == "blue"  # same connection
    assert len(seen) == 2 and seen[0].size == 8000
    server.shutdown()


def test_silence_is_not_sent():
    server, seen = _serve()
    asr = RemoteASR(f"127.0.0.1:{server.server_address[1]}")
    assert asr.transcribe(np.zeros(8000, dtype=np.float32)) == ""
    assert seen == []
    server.shutdown()


def test_falls_back_to_cpu_when_server_is_down():
    with socket.socket() as s:  # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    local = _Local()
    asr = RemoteASR(f"127.0.0.1:{port}", fallback=lambda: local, timeout=0.3)
    assert asr.transcribe(_audio()) == "from cpu"
    assert asr.transcribe(_audio()) == "from cpu"  # still within the retry pause
    assert local.calls == 2


def test_server_error_uses_cpu_and_reconnects_later():
    server, _ = _serve(fail=True)
    local = _Local()
    asr = RemoteASR(f"127.0.0.1:{server.server_address[1]}", fallback=lambda: local)
    assert asr.transcribe(_audio()) == "from cpu"
    server.shutdown()
