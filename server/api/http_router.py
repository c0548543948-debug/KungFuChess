"""
נתיבי HTTP רגילים, להבדיל מה-WebSocket.

מממש את התיבה /health מהתרשים ("Health check / version info").
הקובץ היה ריק לחלוטין.
"""
import time

from fastapi import APIRouter

from server.api.connection_manager import connections
from server.services.game_manager import manager
from server.services.matchmaker import matchmaker

router = APIRouter()

VERSION = "0.3.0"
_STARTED_AT = time.time()


@router.get("/health")
def health() -> dict:
    """
    בדיקת חיות ומידע גרסה.

    בשרת מקומי חד-תהליכי זה בעיקר תיעוד עצמי, אבל זו נקודת הכניסה
    הסטנדרטית שכל מנטר מצפה למצוא, וגם דרך נוחה לראות מה קורה בשרת
    בלי לפתוח לקוח.
    """
    return {
        "status": "ok",
        "version": VERSION,
        "uptime_sec": round(time.time() - _STARTED_AT, 1),
        "connections": connections.count(),
        "active_rooms": manager.room_count(),
        "active_games": manager.game_count(),
        "waiting_for_match": matchmaker.waiting_count(),
    }
