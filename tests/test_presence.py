import asyncio
import json
import os
import struct
import threading
import time
import unittest

from cdclauncher import presence


class FakeDiscord:
    """Answers on a pipe of its own, like Discord does."""
    count = 0

    def __init__(self, refuse=False):
        FakeDiscord.count += 1
        self.pipe = rf"\\.\pipe\cdc-test-{os.getpid()}-{FakeDiscord.count}"
        self.refuse = refuse

    def open(self):
        self.got, self.hung_up = [], threading.Event()
        self.loop = asyncio.ProactorEventLoop()
        ready = threading.Event()
        self.thread = threading.Thread(target=self.run, args=(ready,))
        self.thread.start()
        ready.wait(5)

    def run(self, ready):
        async def start():
            self.stop = asyncio.Event()

            def connected():
                reader = asyncio.StreamReader()
                return asyncio.StreamReaderProtocol(reader, self.talk)
            servers = await self.loop.start_serving_pipe(connected, self.pipe)
            ready.set()
            await self.stop.wait()
            for server in servers:
                server.close()
            for writer in self.writers:
                writer.close()
            await asyncio.sleep(.05)
        self.writers = []
        self.loop.run_until_complete(start())
        self.loop.close()

    async def talk(self, reader, writer):
        self.writers.append(writer)

        def send(kind, data):
            data = json.dumps(data).encode()
            writer.write(struct.pack("<II", kind, len(data)) + data)
        try:
            while True:
                kind, size = struct.unpack("<II", await reader.readexactly(8))
                data = json.loads(await reader.readexactly(size))
                self.got.append((kind, data))
                if kind == presence.HELLO and self.refuse:
                    send(presence.CLOSE, {"code": 4000,
                                          "message": "Invalid Client ID"})
                elif kind == presence.HELLO:
                    send(presence.FRAME, {"cmd": "DISPATCH", "evt": "READY"})
                elif kind == presence.FRAME:
                    send(presence.PING, {"n": 1})
                    send(presence.FRAME, {"cmd": data["cmd"], "evt": None,
                                          "nonce": data["nonce"]})
        except (asyncio.IncompleteReadError, OSError):
            self.hung_up.set()

    def close(self):
        self.loop.call_soon_threadsafe(self.stop.set)
        self.thread.join(5)


class PresenceTest(unittest.TestCase):
    def wait_for(self, check):
        end = time.time() + 5
        while not check():
            self.assertLess(time.time(), end, "took too long")
            time.sleep(.01)

    def start(self, discord):
        made = presence.Presence("123", 42, ["no such pipe", discord.pipe],
                                 .05)
        self.addCleanup(made.join, 5)
        self.addCleanup(made.stop)
        made.start()
        return made

    def activities(self, discord):
        return [d["args"] for k, d in discord.got if k == presence.FRAME]

    def test_shown_until_stopped(self):
        discord = FakeDiscord()
        discord.open()
        self.addCleanup(discord.close)
        made = self.start(discord)
        self.wait_for(lambda: len(self.activities(discord)) > 2)
        self.assertEqual(discord.got[0], (presence.HELLO,
                                          {"v": 1, "client_id": "123"}))
        for args in self.activities(discord):
            self.assertEqual(args, {"pid": 42, "activity": {
                "name": "Cataclysm: Director's Cut",
                "timestamps": {"start": made.started}}})
        self.assertIn((presence.PONG, {"n": 1}), discord.got)
        self.assertFalse(discord.hung_up.is_set())
        made.stop()
        self.assertTrue(discord.hung_up.wait(5))
        made.join(5)
        self.assertFalse(made.is_alive())

    def test_discord_starts_late_and_restarts(self):
        discord = FakeDiscord()
        made = self.start(discord)
        time.sleep(.2)
        self.assertTrue(made.is_alive())
        for _ in range(2):
            discord.open()
            self.wait_for(lambda: self.activities(discord))
            shown = self.activities(discord)[0]["activity"]
            self.assertEqual(shown["timestamps"], {"start": made.started})
            discord.close()
        self.assertTrue(made.is_alive())

    def test_refused(self):
        discord = FakeDiscord(refuse=True)
        discord.open()
        self.addCleanup(discord.close)
        with self.assertLogs("launcher", "WARNING") as logs:
            made = self.start(discord)
            made.join(5)
        self.assertFalse(made.is_alive())
        self.assertIn("Invalid Client ID", logs.output[0])


if __name__ == "__main__":
    unittest.main()
