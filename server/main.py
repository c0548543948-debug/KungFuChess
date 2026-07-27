import asyncio
import time
from fastapi import FastAPI, WebSocket
from server.db.database import init_db
from server.api.websocket_handler import handler, broadcast_to_room
from server.bus.event_bus import bus
from server.bus.events import GameEvent
from server.services import elo_service, game_service, room_service
from server.serializer import serialize_snapshot

app = FastAPI()

# קצב שידור המצב ללקוחות, בשניות. מנותק בכוונה מקצב הטיק של הסימולציה:
# דיוק הסימולציה ועלות הרשת הם שני שיקולים נפרדים.
# הלקוח מבצע אינטרפולציה בין ה-snapshots ומצייר ב-60fps, ולכן הוא לא זקוק
# לנתונים בכל פריים — רק לנקודות עיגון מספיק צפופות כדי לא לסטות.
BROADCAST_INTERVAL_SEC = 0.1   # 10Hz

# מתי שודר snapshot לאחרונה בכל חדר: room_id → time.time()
_last_broadcast: dict[str, float] = {}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await handler(ws)


def on_game_over(data: dict):
    winner = data.get("winner")
    loser = data.get("loser")
    room_id = data.get("room_id")
    if winner and loser:
        elo_service.update_ratings(winner, loser)
    game_service.end_game(room_id)


def on_move_made(data: dict):
    print(f"[LOG] {data['username']} moved: {data['command']} in room {data['room_id']}")


def on_player_connected(data: dict):
    print(f"[LOG] {data['username']} connected")


def on_player_disconnected(data: dict):
    print(f"[LOG] {data['username']} disconnected from room {data['room_id']}")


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
                room = room_service.get_room_by_id(room_id)
                loser_color = captured_kings[0]
                winner_color = "black" if loser_color == "white" else "white"
                winner = room["white"] if winner_color == "white" else room["black"]
                loser = room["black"] if winner_color == "white" else room["white"]
                _last_broadcast.pop(room_id, None)
                bus.publish(GameEvent.GAME_OVER, {
                    "winner": winner,
                    "loser": loser,
                    "room_id": room_id
                })

        await asyncio.sleep(0.016)


@app.on_event("startup")
async def startup():
    init_db()
    bus.subscribe(GameEvent.GAME_OVER, on_game_over)
    bus.subscribe(GameEvent.MOVE_MADE, on_move_made)
    bus.subscribe(GameEvent.PLAYER_CONNECTED, on_player_connected)
    bus.subscribe(GameEvent.PLAYER_DISCONNECTED, on_player_disconnected)
    asyncio.create_task(game_loop())