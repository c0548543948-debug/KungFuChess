"""
ConnectionManager — התיבה "Manages connections" מהתרשים.

מחליף את ה-dict הגלובלי _connections שהיה ב-websocket_handler.
אחראי על: הוספה/הסרה של חיבורים, שליחה לשחקן בודד, ושידור לחדר שלם.

השידור מסרלז את ההודעה פעם אחת ומשתמש ב-send_text לכל נמען. ws.send_json
מריץ json.dumps מחדש לכל אחד, וזה התחיל להיות מורגש כשעברנו ל-snapshot
כל 100ms — במיוחד בחדר עם צופים.
"""
import json

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        # username → WebSocket
        self._connections: dict[str, WebSocket] = {}

    # --- מחזור חיים ---------------------------------------------------- #

    def add(self, username: str, ws: WebSocket) -> None:
        self._connections[username] = ws

    def remove(self, username: str) -> None:
        self._connections.pop(username, None)

    def is_connected(self, username: str) -> bool:
        return username in self._connections

    def get(self, username: str) -> WebSocket | None:
        return self._connections.get(username)

    def count(self) -> int:
        return len(self._connections)

    # --- שליחה ---------------------------------------------------------- #

    async def send_to_player(self, username: str, data: dict) -> bool:
        """
        שולח הודעה לשחקן בודד. מחזיר True אם נשלחה בפועל.
        מסיר את החיבור אם השליחה נכשלה (הצד השני כבר לא שם).
        """
        ws = self._connections.get(username)
        if ws is None:
            return False
        try:
            await ws.send_text(json.dumps(data))
            return True
        except Exception:
            self.remove(username)
            return False

    async def broadcast(self, usernames: list[str], data: dict) -> None:
        """משדר הודעה זהה לרשימת נמענים, עם סריאליזציה אחת בלבד."""
        payload = json.dumps(data)
        for username in usernames:
            ws = self._connections.get(username)
            if ws is None:
                continue
            try:
                await ws.send_text(payload)
            except Exception:
                self.remove(username)


connections = ConnectionManager()
