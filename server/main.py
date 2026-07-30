import asyncio
import time

from fastapi import FastAPI, WebSocket

from server.api.connection_manager import connections
from server.api.http_router import router as http_router
from server.api.websocket_handler import (
    handler, broadcast_to_room, handle_resign, _user_rooms,
)
from server.bus import subscribers
from server.bus.event_bus import bus
from server.bus.events import GameEvent
from server.config import DISCONNECT_RESIGN_SEC
from server.db.database import init_db
from server.serializer import serialize_snapshot
from server.services import game_service, token_service
from server.services.game_manager import manager
from server.services.matchmaker import matchmaker

app = FastAPI()
app.include_router(http_router)

# קצב שידור המצב ללקוחות, בשניות. מנותק בכוונה מקצב הטיק של הסימולציה:
# דיוק הסימולציה ועלות הרשת הם שני שיקולים נפרדים.
# הלקוח מבצע אינטרפולציה בין ה-snapshots ומצייר ב-60fps, ולכן הוא לא זקוק
# לנתונים בכל פריים — רק לנקודות עיגון מספיק צפופות כדי לא לסטות.
BROADCAST_INTERVAL_SEC = 0.1   # 10Hz

# מתי שודר snapshot לאחרונה בכל חדר: room_id → time.time()
_last_broadcast: dict[str, float] = {}

# שחקנים מנותקים שממתינים ל-resign אוטומטי: username → זמן הניתוק
_pending_resign: dict[str, float] = {}

# הערך האחרון של seconds_left ששודר לכל שחקן מנותק: username → int.
# בלעדיו ההודעה נשלחה בכל טיק של הלולאה — 60 פעמים בשנייה עבור מספר
# שמשתנה פעם בשנייה.
_last_countdown_sent: dict[str, int] = {}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await handler(ws)


# --------------------------------------------------------------------- #
#  מנויי bus שנשארים כאן (מחזור חיים, להבדיל מתיעוד)                       #
# --------------------------------------------------------------------- #

def on_game_over(data: dict):
    """
    מפנה את החדר בתום משחק.
    עדכון הדירוגים עבר ל-ScoreTracker ב-server/bus/subscribers.py.
    """
    room_id = data.get("room_id")
    _last_broadcast.pop(room_id, None)

    # משחררים את השחקנים מהחדר שנסגר, אחרת הם יישארו משויכים לחדר
    # שכבר לא קיים ולא יוכלו להתחיל משחק חדש.
    for username, bound_room in list(_user_rooms.items()):
        if bound_room == room_id:
            _user_rooms.pop(username, None)

    manager.remove_room(room_id)


def on_player_disconnected(data: dict):
    """
    מתחיל ספירה לאחור ל-resign אוטומטי (שקופית 5).
    התיעוד עצמו נעשה ב-ConnectionLogTracker.
    """
    username = data.get("username")
    if username and data.get("room_id"):
        _pending_resign[username] = time.time()


def on_player_connected(data: dict):
    """חיבור מחדש בתוך חלון הזמן מבטל את ה-resign הממתין."""
    _forget_countdown(data.get("username"))


# --------------------------------------------------------------------- #
#  הלולאה הראשית                                                          #
# --------------------------------------------------------------------- #

async def _tick_disconnects(now: float) -> None:
    """
    ספירה לאחור לשחקנים מנותקים: משדר את הזמן שנותר, ומכריז resign
    כשהוא נגמר. DISCONNECT_RESIGN_SEC ישב ב-config ואיש לא קרא לו.

    ההודעה משודרת רק כשהמספר עצמו משתנה. קודם לכן היא נשלחה בכל טיק
    של הלולאה — כ-60 הודעות בשנייה לכל אחד בחדר, כדי להציג מספר שלם
    שיורד פעם בשנייה. חוץ מהתעבורה, זה גם 60 חבילות בשנייה שנופלות
    על ה-gateway בלי שום ערך.
    """
    for username, disconnected_at in list(_pending_resign.items()):
        room_id = _user_rooms.get(username)
        if not room_id or manager.get_room(room_id) is None:
            _forget_countdown(username)
            continue

        remaining = DISCONNECT_RESIGN_SEC - (now - disconnected_at)

        if remaining <= 0:
            _forget_countdown(username)
            await handle_resign(username, room_id)
            continue

        seconds_left = int(remaining) + 1
        if _last_countdown_sent.get(username) == seconds_left:
            continue

        _last_countdown_sent[username] = seconds_left
        await broadcast_to_room(room_id, {
            "type": "opponent_disconnected",
            "username": username,
            "seconds_left": seconds_left,
        })


def _forget_countdown(username: str) -> None:
    """מסיר שחקן מהספירה לאחור ומהזיכרון של מה שכבר שודר לו."""
    _pending_resign.pop(username, None)
    _last_countdown_sent.pop(username, None)


async def _tick_matchmaking() -> None:
    """מודיע לממתינים שעברה דקה בלי יריב (שקופית 5)."""
    for username in matchmaker.expired():
        await connections.send_to_player(username, {
            "type": "match_not_found",
            "message": "לא נמצא יריב מתאים. נסה שוב.",
        })


async def game_loop():
    while True:
        now = time.time()

        for room_id in list(game_service._games.keys()):
            captured_kings, board_changed = game_service.advance_game(room_id)

            # שני טריגרים לשידור:
            #   board_changed — משהו קרה ממש עכשיו (נחיתה, אכילה), משדרים מיד
            #   due           — עברו 100ms מהשידור האחרון, משדרים בכל מקרה
            # השידור התקופתי הוא העיקר: קודם לכן, במהלך תנועה ארוכה, הלקוח
            # לא קיבל שום עדכון וניחש לבד עד הסוף. עכשיו הוא מתוקן 10 פעמים
            # בשנייה, וכל סטייה נשארת קטנה מ-100ms.
            due = (now - _last_broadcast.get(room_id, 0.0)) >= BROADCAST_INTERVAL_SEC
            if board_changed or due:
                snapshot = game_service.get_snapshot(room_id)
                if snapshot:
                    _last_broadcast[room_id] = now
                    await broadcast_to_room(room_id, {
                        "type": "snapshot",
                        "snapshot": serialize_snapshot(snapshot)
                    })

            if captured_kings:
                room = manager.get_room(room_id)
                if not room:
                    continue
                loser_color = captured_kings[0]
                winner_color = "black" if loser_color == "white" else "white"
                winner = room["white"] if winner_color == "white" else room["black"]
                loser = room["black"] if winner_color == "white" else room["white"]
                await broadcast_to_room(room_id, {
                    "type": "game_over", "winner": winner,
                    "loser": loser, "reason": "king_captured",
                })
                bus.publish(GameEvent.GAME_OVER, {
                    "winner": winner,
                    "loser": loser,
                    "room_id": room_id
                })

        await _tick_disconnects(now)
        await _tick_matchmaking()

        await asyncio.sleep(0.016)


@app.on_event("startup")
async def startup():
    init_db()

    warning = token_service.startup_warning()
    if warning:
        print(warning)

    # מנויי התיעוד והניקוד — התיבה SUBSCRIBERS בתרשים
    subscribers.register_all(bus)

    # מנויי מחזור חיים
    bus.subscribe(GameEvent.GAME_OVER, on_game_over)
    bus.subscribe(GameEvent.PLAYER_CONNECTED, on_player_connected)
    bus.subscribe(GameEvent.PLAYER_DISCONNECTED, on_player_disconnected)

    asyncio.create_task(game_loop())
