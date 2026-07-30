import threading
import asyncio
import websockets
import json

# כמה להמתין בין ניסיונות חיבור. קצר מספיק כדי שהשחקן לא ירגיש, וארוך
# מספיק כדי לא להציף שרת שנפל.
RECONNECT_DELAY_SEC = 1.0


class WSClient:
    """
    חיבור ה-WebSocket אל השרת, בת'רד נפרד.

    עד היום החיבור היה חד-פעמי: _listen הסתיים כשהשרת ניתק, הת'רד מת,
    והלקוח נשאר עם חלון פתוח שלא מקבל עוד כלום. עכשיו החיבור מתבצע
    בלולאה, ואחרי כל התחברות חוזרת נשלחת ההודעה שמחזירה את הזהות —
    ראה on_reconnect.
    """

    def __init__(self, on_message, on_reconnect=None):
        self._on_message = on_message
        # on_reconnect מחזיר dict שיישלח מיד עם החיבור החדש, או None.
        # בחרתי בהחזרת ערך ולא בקריאה ל-send מתוך ה-callback, כי הוא רץ
        # בתוך לולאת האירועים של ת'רד הרשת — ושליחה משם דרך
        # run_coroutine_threadsafe היא בקשה מהלולאה לחכות לעצמה.
        self._on_reconnect = on_reconnect
        self._websocket = None
        self._loop = None
        self._connected_event = threading.Event()
        self._should_run = True
        self._has_connected_before = False

    def connect(self, url: str):
        self._loop = asyncio.new_event_loop()
        thread = threading.Thread(target=self._run, args=(url,), daemon=True)
        thread.start()
        self._connected_event.wait(timeout=5)   # מחכה עד שהחיבור הראשון קיים

    def close(self):
        """עוצר את לולאת ההתחברות מחדש. נקרא ביציאה מסודרת."""
        self._should_run = False

    @property
    def is_connected(self) -> bool:
        return self._websocket is not None

    def _run(self, url: str):
        self._loop.run_until_complete(self._reconnect_loop(url))

    async def _reconnect_loop(self, url: str):
        while self._should_run:
            try:
                await self._listen(url)
            except Exception:
                # נפילת רשת, שרת שירד, או סגירה יזומה. בכל המקרים
                # מנסים שוב — ואם השרת באמת נעלם, פשוט נמשיך לנסות
                # בשקט עד שהמשתמש יסגור את החלון.
                pass

            self._websocket = None
            if not self._should_run:
                return
            await asyncio.sleep(RECONNECT_DELAY_SEC)

    async def _listen(self, url: str):
        async with websockets.connect(url) as ws:
            self._websocket = ws

            if self._has_connected_before and self._on_reconnect:
                payload = self._on_reconnect()
                if payload:
                    await ws.send(json.dumps(payload))

            self._has_connected_before = True
            self._connected_event.set()

            async for message in ws:
                self._on_message(json.loads(message))

    def send(self, data: dict):
        if self._websocket is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._websocket.send(json.dumps(data)),
            self._loop
        )
