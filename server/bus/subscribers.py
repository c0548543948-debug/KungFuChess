"""
מנויי ה-EventBus — התיבה SUBSCRIBERS מהתרשים.

שקופית 1 במצגת דורשת להשתמש ב-bus עבור "Update Scores" ו-"Update Move Logs".
קודם לכן היו כאן פונקציות print חופשיות ב-server/main.py, ועדכון ה-ELO
היה מוטמע בתוך on_game_over. כאן זה הופך למחלקות מנויים אמיתיות.

שקופית 7 דורשת לוגים בשני הצדדים על כל פעילות לקוח/שרת — לכן הלוגים
נכתבים גם לקובץ ולא רק למסך.
"""
import logging
import pathlib

from server.bus.events import GameEvent
from server.db.user_repository import get_rating
from server.services import elo_service

LOG_DIR = pathlib.Path("server/logs")


def _make_logger(name: str, filename: str) -> logging.Logger:
    """יוצר logger שכותב גם לקובץ וגם למסך."""
    logger = logging.getLogger(name)
    if logger.handlers:                 # כבר הוגדר, לא מכפילים handlers
        return logger

    logger.setLevel(logging.INFO)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(LOG_DIR / filename, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s  %(levelname)-7s  %(message)s"))
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(logging.Formatter("[%(name)s] %(message)s"))
    logger.addHandler(stream_handler)

    return logger


class ScoreTracker:
    """מנוי GAME_OVER — מעדכן דירוגי ELO ומתעד את התוצאה."""

    def __init__(self):
        self._log = _make_logger("score", "scores.log")

    def on_game_over(self, data: dict) -> None:
        winner = data.get("winner")
        loser = data.get("loser")
        room_id = data.get("room_id")

        if not winner or not loser:
            self._log.warning("משחק בחדר %s הסתיים בלי שני שחקנים מזוהים", room_id)
            return

        before_w, before_l = get_rating(winner), get_rating(loser)
        elo_service.update_ratings(winner, loser)
        after_w, after_l = get_rating(winner), get_rating(loser)

        self._log.info(
            "חדר %s | מנצח %s: %d -> %d (%+d) | מפסיד %s: %d -> %d (%+d)",
            room_id, winner, before_w, after_w, after_w - before_w,
            loser, before_l, after_l, after_l - before_l,
        )


class MoveLogTracker:
    """מנוי MOVE_MADE / JUMP_MADE — שומר לוג של כל מהלך."""

    def __init__(self):
        self._log = _make_logger("moves", "moves.log")
        self._counts: dict[str, int] = {}      # room_id → מספר מהלכים

    def on_move_made(self, data: dict) -> None:
        self._record("MOVE", data)

    def on_jump_made(self, data: dict) -> None:
        self._record("JUMP", data)

    def _record(self, kind: str, data: dict) -> None:
        room_id = data.get("room_id")
        self._counts[room_id] = self._counts.get(room_id, 0) + 1
        self._log.info("חדר %s | #%d | %s | %s | %s",
                       room_id, self._counts[room_id], kind,
                       data.get("username"), data.get("command"))

    def move_count(self, room_id: str) -> int:
        return self._counts.get(room_id, 0)


class ConnectionLogTracker:
    """מנוי חיבור/ניתוק — נדרש בשקופית 7 (לוג של כל פעילות)."""

    def __init__(self):
        self._log = _make_logger("conn", "connections.log")

    def on_player_connected(self, data: dict) -> None:
        self._log.info("התחבר: %s", data.get("username"))

    def on_player_disconnected(self, data: dict) -> None:
        self._log.info("התנתק: %s (חדר %s)", data.get("username"), data.get("room_id"))


# מופעים יחידים
score_tracker = ScoreTracker()
move_log_tracker = MoveLogTracker()
connection_log_tracker = ConnectionLogTracker()


def register_all(bus) -> None:
    """מחבר את כל המנויים ל-bus. נקרא פעם אחת בעליית השרת."""
    bus.subscribe(GameEvent.GAME_OVER, score_tracker.on_game_over)
    bus.subscribe(GameEvent.MOVE_MADE, move_log_tracker.on_move_made)
    bus.subscribe(GameEvent.JUMP_MADE, move_log_tracker.on_jump_made)
    bus.subscribe(GameEvent.PLAYER_CONNECTED, connection_log_tracker.on_player_connected)
    bus.subscribe(GameEvent.PLAYER_DISCONNECTED, connection_log_tracker.on_player_disconnected)
