"""Shows the game on Discord while it runs.

Discord listens on a local pipe and shows the activity until we hang up.
"""
import json
import logging
import struct
import threading
import time
import uuid

from . import GAME

PIPES = [rf"\\.\pipe\discord-ipc-{n}" for n in range(10)]
HELLO, FRAME, CLOSE, PING, PONG = range(5)
log = logging.getLogger("launcher")


class Refused(Exception):
    pass


def read(pipe, size):
    data = b""
    while len(data) < size:
        if not (more := pipe.read(size - len(data))):
            raise EOFError
        data += more
    return data


def send(pipe, kind, data):
    data = json.dumps(data).encode()
    pipe.write(struct.pack("<II", kind, len(data)) + data)


def answer(pipe):
    while True:
        kind, size = struct.unpack("<II", read(pipe, 8))
        data = json.loads(read(pipe, size))
        if kind == PING:
            send(pipe, PONG, data)
        elif kind == CLOSE or data.get("evt") == "ERROR":
            raise Refused(data.get("message") or data.get("data"))
        else:
            return data


class Presence(threading.Thread):
    def __init__(self, app, pid, pipes=PIPES, pause=15):
        super().__init__(daemon=True)
        self.app, self.pid = app, pid
        self.pipes, self.pause = pipes, pause
        self.started = int(time.time())
        self.over = threading.Event()

    def stop(self):
        self.over.set()

    def run(self):
        while not self.over.is_set():
            for name in self.pipes:
                try:
                    with open(name, "r+b", buffering=0) as pipe:
                        self.show(pipe)
                    break
                except (OSError, EOFError):
                    # not running, or closed in the meantime
                    continue
                except (Refused, ValueError) as error:
                    log.warning("discord: %s", error)
                    return
            self.over.wait(self.pause)

    def show(self, pipe):
        send(pipe, HELLO, {"v": 1, "client_id": self.app})
        answer(pipe)
        while not self.over.is_set():
            # once is enough, but this way we notice when Discord closes
            send(pipe, FRAME, {
                "cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()),
                "args": {"pid": self.pid, "activity": {
                    # the registered name can't have a colon
                    "name": GAME,
                    "timestamps": {"start": self.started}}}})
            answer(pipe)
            self.over.wait(self.pause)
