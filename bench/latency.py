"""A TCP relay that adds a fixed delay, to measure what a network round trip costs.

The app connects to the relay instead of MariaDB; the relay forwards every byte,
holding each chunk for half the round-trip time in each direction. Order is kept,
and a chunk is never held longer than its own delay, so the relay adds exactly one
round trip per statement the client waits for, as a real network would.

    with DelayRelay("127.0.0.1", 3306, rtt_ms=5) as relay:
        connect(mode, host="127.0.0.1", port=relay.port)

It simulates distance; it does not model bandwidth, packet loss or TLS.
"""
import queue
import socket
import threading
import time


class _Pipe(threading.Thread):
    """Copies one direction of one connection, delaying each chunk."""

    def __init__(self, src, dst, delay_s):
        super().__init__(daemon=True)
        self.src, self.dst, self.delay_s = src, dst, delay_s
        self.chunks = queue.Queue()

    def run(self):
        sender = threading.Thread(target=self._send, daemon=True)
        sender.start()
        try:
            while True:
                data = self.src.recv(65536)
                self.chunks.put((time.monotonic() + self.delay_s, data))
                if not data:
                    break
        except OSError:
            self.chunks.put((0, b""))
        sender.join()

    def _send(self):
        try:
            while True:
                due, data = self.chunks.get()
                wait = due - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                if not data:
                    self.dst.shutdown(socket.SHUT_WR)
                    break
                self.dst.sendall(data)
        except OSError:
            pass


class DelayRelay:
    def __init__(self, target_host, target_port, rtt_ms):
        self.target = (target_host, target_port)
        self.delay_s = rtt_ms / 2000.0              # half the round trip each way
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(16)
        self.port = self.server.getsockname()[1]
        self._stop = False
        self._thread = threading.Thread(target=self._accept, daemon=True)

    def _accept(self):
        while not self._stop:
            try:
                client, _ = self.server.accept()
            except OSError:
                break
            upstream = socket.create_connection(self.target)
            for s in (client, upstream):
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            _Pipe(client, upstream, self.delay_s).start()
            _Pipe(upstream, client, self.delay_s).start()

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop = True
        self.server.close()
