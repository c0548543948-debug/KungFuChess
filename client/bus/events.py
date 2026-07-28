"""
אירועי הלקוח.

נפרד לחלוטין מ-GameEvent של השרת: שם האירועים מתארים מה קרה במערכת
(שחקן התחבר, מהלך בוצע), וכאן הם מתארים מה קרה מנקודת המבט של המשתמש
היושב מול המסך. חמשת האירועים תואמים לחמשת קבצי הקול.
"""
from enum import Enum


class ClientEvent(Enum):
    MOVE_PLAYED = "move_played"        # מהלך בוצע בלוח (של מי מהצדדים)
    PIECE_CAPTURED = "piece_captured"  # כלי נאכל
    PAWN_PROMOTED = "pawn_promoted"    # רגלי הוכתר
    MOVE_REJECTED = "move_rejected"    # המהלך שלי נדחה
    GAME_ENDED = "game_ended"          # המשחק הסתיים