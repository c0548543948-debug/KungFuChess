import threading
import asyncio
import websockets
import json


class WSClient:
    def __init__(self, on_message):
        self._on_message = on_message
        self._websocket = None
        self._loop = None
        self._connected_event = threading.Event()  # ← דגל שמאותת שהחיבור קיים

    def connect(self, url: str):
        self._loop = asyncio.new_event_loop()
        thread = threading.Thread(
            target=self._run,
            args=(url,),
            daemon=True
        )
        thread.start()
        self._connected_event.wait(timeout=5)  # ← מחכה עד שהחיבור קיים (או 5 שניות)

    def _run(self, url: str):
        self._loop.run_until_complete(self._listen(url))

    async def _listen(self, url: str):
        async with websockets.connect(url) as ws:
            self._websocket = ws
            self._connected_event.set()  # ← מאותת שהחיבור מוכן
            async for message in ws:
                data = json.loads(message)
                self._on_message(data)

    def send(self, data: dict):
        if self._websocket is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._websocket.send(json.dumps(data)),
            self._loop
        )