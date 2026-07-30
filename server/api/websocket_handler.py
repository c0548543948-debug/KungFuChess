"""
נקודת הכניסה /ws — התיבה "WebSocket endpoint" מהתרשים.

המצב הגלובלי שהיה כאן (_connections) עבר ל-ConnectionManager, וניהול
החדרים עבר ל-GameManager. הקובץ הזה מנתב הודעות בלבד.
"""
import asyncio
import time

from fastapi import WebSocket

from server.api.connection_manager import connections
from server.bus.event_bus import bus
from server.bus.events import GameEvent
from server.schemas.auth_schemas import (LoginRequest, LoginResponse,
                                         RegisterRequest, ResumeRequest)
from server.schemas.game_schemas import MoveRequest, MoveEvent, JumpEvent
from server.services import auth_service, game_service, token_service
from server.services.game_manager import manager
from server.services.matchmaker import matchmaker
from server.db.user_repository import get_rating
from server.serializer import serialize_snapshot

# username → room_id. נשמר כאן כי זה שיוך של חיבור, לא של חדר.
_user_rooms: dict[str, str] = {}


async def send(ws: WebSocket, data: dict):
    await ws.send_json(data)


async def broadcast_to_room(room_id: str, data: dict):
    """משדר לכל מי שנמצא בחדר — שני השחקנים והצופים."""
    await connections.broadcast(manager.players_in(room_id), data)


async def broadcast_snapshot(room_id: str) -> None:
    """שולח את מצב הלוח הנוכחי לכל החדר."""
    snapshot = game_service.get_snapshot(room_id)
    if snapshot:
        await broadcast_to_room(room_id, {
            "type": "snapshot",
            "snapshot": serialize_snapshot(snapshot)
        })


def game_start_payload(room_id: str, color: str) -> dict:
    """
    הודעת פתיחת משחק, כולל שמות שני השחקנים והדירוגים שלהם.
    הלקוח זקוק להם כדי להציג את הפאנל הצדדי — קודם לכן נשלחו
    room_id וצבע בלבד, ולכן לא היה לו מושג מול מי הוא משחק.
    """
    room = manager.get_room(room_id) or {}
    white, black = room.get("white"), room.get("black")
    return {
        "type": "game_start",
        "room_id": room_id,
        "color": color,
        "white": white,
        "black": black,
        "ratings": {
            "white": get_rating(white) if white else None,
            "black": get_rating(black) if black else None,
        },
    }


# --------------------------------------------------------------------- #
#  ניתוב                                                                  #
# --------------------------------------------------------------------- #

async def handler(ws: WebSocket):
    await ws.accept()
    username = None
    room_id = None

    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type")

            if msg_type == "login":
                username, room_id = await handle_login(ws, data)
            elif msg_type == "register":
                username, room_id = await handle_register(ws, data)
            elif msg_type == "resume":
                username, room_id = await handle_resume(ws, data)
            elif msg_type == "play":
                room_id = await handle_play(ws, username)
            elif msg_type == "room":
                room_id = await handle_room(ws, username, data)
            elif msg_type == "move":
                await handle_move(ws, username, room_id, data)
            elif msg_type == "jump":
                await handle_jump(ws, username, room_id, data)
            elif msg_type == "resign":
                await handle_resign(username, room_id)

    except Exception:
        pass

    finally:
        if username:
            await handle_disconnect(username, room_id)


async def handle_disconnect(username: str, room_id: str | None) -> None:
    """
    ניתוק שחקן. לא מכריז מיד על הפסד — שקופית 5 דורשת המתנה של
    DISCONNECT_RESIGN_SEC עם ספירה לאחור, כדי לאפשר חיבור מחדש.
    ה-game_loop הוא זה שסופר ומכריז אם הזמן נגמר.
    """
    connections.remove(username)
    matchmaker.remove(username)

    actual_room_id = room_id or _user_rooms.get(username)
    bus.publish(GameEvent.PLAYER_DISCONNECTED, {
        "username": username,
        "room_id": actual_room_id
    })


# --------------------------------------------------------------------- #
#  לוגין ולובי                                                            #
# --------------------------------------------------------------------- #

async def handle_login(ws: WebSocket, data: dict):
    """כניסה למשתמש קיים."""
    req = LoginRequest.model_validate(data)
    return await _authenticate(ws, auth_service.login, req.username, req.password)


async def handle_register(ws: WebSocket, data: dict):
    """
    הרשמה. מחזירה את אותם סוגי הודעות כמו כניסה, מפני שמבחינת הלקוח
    התוצאה זהה — הוא מחובר ומחזיק טוקן. ההבדל מגיע בשדה message.
    """
    req = RegisterRequest.model_validate(data)
    return await _authenticate(ws, auth_service.register, req.username, req.password)


async def _authenticate(ws: WebSocket, action, username: str, password: str):
    """
    המסלול המשותף לכניסה ולהרשמה.

    ה-to_thread כאן אינו קישוט. גיבוב scrypt לוקח כ-40 מילישניות של
    מעבד, וקריאה סינכרונית בתוך handler אסינכרוני עוצרת את כל לולאת
    האירועים — כלומר בזמן שמשתמש אחד מתחבר, כל המשחקים על אותו שרת
    קופאים לארבעה טיקים. הרצה ב-thread נפרד משחררת את הלולאה.
    """
    result = await asyncio.to_thread(action, username, password)
    response = LoginResponse(**result)

    if not response.success:
        await send(ws, {"type": "login_failed", "message": response.message})
        return None, None

    connections.add(username, ws)
    await send(ws, {"type": "login_ok", "rating": response.rating,
                    "token": response.token, "message": response.message})
    bus.publish(GameEvent.PLAYER_CONNECTED, {"username": username})
    return username, None


async def handle_resume(ws: WebSocket, data: dict):
    """
    חיבור מחדש עם טוקן, אחרי שהרשת נפלה.

    אין כאן גיבוב ואין פנייה לסיסמה — רק אימות חתימה, ולכן זה מהיר.
    הפרסום של PLAYER_CONNECTED הוא הקריטי: הוא מבטל את ספירת ה-resign
    האוטומטי שהתחילה בניתוק, וכך השחקן חוזר למשחק שעדיין רץ.
    """
    req = ResumeRequest.model_validate(data)
    username = token_service.verify(req.token)

    if username is None:
        await send(ws, {"type": "resume_failed",
                        "message": "הטוקן אינו תקף. יש להתחבר מחדש."})
        return None, None

    connections.add(username, ws)
    room_id = _user_rooms.get(username)
    await send(ws, {"type": "resume_ok", "username": username,
                    "rating": get_rating(username), "room_id": room_id})
    bus.publish(GameEvent.PLAYER_CONNECTED, {"username": username})
    return username, room_id


async def handle_play(ws: WebSocket, username: str):
    """כפתור Play — quick match לפי ELO ±100 (שקופית 5)."""
    rating = get_rating(username)
    opponent = matchmaker.find_match(username, rating)

    if not opponent:
        matchmaker.add(username, rating)
        await send(ws, {"type": "waiting"})
        return None

    matchmaker.remove(opponent)
    room = manager.create_match_room(opponent, username)
    room_id = room["room_id"]

    _user_rooms[username] = room_id
    _user_rooms[opponent] = room_id

    await send(ws, game_start_payload(room_id, "black"))
    await connections.send_to_player(opponent, game_start_payload(room_id, "white"))
    await broadcast_snapshot(room_id)
    return room_id


async def handle_room(ws: WebSocket, username: str, data: dict):
    """כפתור Room — Create / Join (שקופית 6)."""
    action = data.get("action")

    if action == "create":
        room = manager.create_room(username)
        room_id = room["room_id"]
        _user_rooms[username] = room_id
        await send(ws, {"type": "room_created", "room_id": room_id})
        return room_id

    if action == "join":
        room_id = data.get("room_id")
        room = manager.join_room(room_id, username)

        if room is None:
            await send(ws, {"type": "room_error", "message": "חדר לא קיים"})
            return None

        _user_rooms[username] = room_id
        is_viewer = username in room["viewers"]
        await send(ws, {
            "type": "room_joined",
            "room_id": room_id,
            "role": "viewer" if is_viewer else "black",
        })

        if room["black"] == username:
            # החדר התמלא — המשחק מתחיל לשני הצדדים
            await connections.send_to_player(
                room["white"], game_start_payload(room_id, "white"))
            await send(ws, game_start_payload(room_id, "black"))
        elif is_viewer:
            # צופה מקבל את פרטי המשחק כדי שהפאנל שלו יהיה מלא
            await send(ws, game_start_payload(room_id, "viewer"))

        await broadcast_snapshot(room_id)
        return room_id

    await send(ws, {"type": "room_error", "message": "פעולה לא מוכרת"})
    return None


# --------------------------------------------------------------------- #
#  מהלכים                                                                 #
# --------------------------------------------------------------------- #

def _actor_color(room_id: str, username: str) -> str | None:
    """
    הצבע של השולח, מהזהות המאומתת בלבד.
    צופה או מי שאינו בחדר מקבל None, ואז המהלך נדחה.
    """
    return manager.color_of(room_id, username)


async def handle_move(ws: WebSocket, username: str, room_id: str, data: dict):
    req = MoveRequest.model_validate(data)
    actual_room_id = room_id or _user_rooms.get(username)

    color = _actor_color(actual_room_id, username)
    if color is None:
        # צופים רשאים לצפות, לא לשחק. קודם לכן לא הייתה כאן שום בדיקה.
        await send(ws, {"type": "move_result",
                        "result": {"IS_ACCEPTED": False, "REASON": "NOT A PLAYER"}})
        return

    result = game_service.handle_move(actual_room_id, req.command, actor_color=color)
    await send(ws, {"type": "move_result", "result": result})

    if not result["IS_ACCEPTED"]:
        return

    start_time_ms = int(time.time() * 1000)
    motion = game_service.get_last_motion_metadata(actual_room_id, start_time_ms)
    if motion:
        event = MoveEvent(
            piece_id=motion["piece_id"],
            from_row=motion["start_row"],
            from_col=motion["start_col"],
            to_row=motion["end_row"],
            to_col=motion["end_col"],
            start_time_ms=motion["start_time_ms"],
            duration_ms=motion["duration_ms"],
            piece_kind=motion["piece_kind"],
            piece_color=motion["piece_color"]
        )
        await broadcast_to_room(actual_room_id, {"type": "motion", "motion": event.model_dump()})

    # לוג המהלכים שמוצג אצל כל מי שבחדר, כולל צופים (שקופית 1: Move Logs)
    await broadcast_to_room(actual_room_id, {
        "type": "move_log", "kind": "move", "username": username,
        "color": color, "command": req.command})

    bus.publish(GameEvent.MOVE_MADE, {
        "username": username, "room_id": actual_room_id, "command": req.command})


async def handle_jump(ws: WebSocket, username: str, room_id: str, data: dict):
    req = MoveRequest.model_validate(data)
    actual_room_id = room_id or _user_rooms.get(username)

    color = _actor_color(actual_room_id, username)
    if color is None:
        await send(ws, {"type": "jump_result",
                        "result": {"IS_ACCEPTED": False, "REASON": "NOT A PLAYER"}})
        return

    result = game_service.handle_jump(actual_room_id, req.command, actor_color=color)
    await send(ws, {"type": "jump_result", "result": result})

    if not result["IS_ACCEPTED"]:
        return

    start_time_ms = int(time.time() * 1000)
    motion = game_service.get_last_motion_metadata(actual_room_id, start_time_ms)
    if motion:
        event = JumpEvent(
            piece_id=motion["piece_id"],
            row=motion["start_row"],
            col=motion["start_col"],
            start_time_ms=motion["start_time_ms"],
            duration_ms=motion["duration_ms"],
            piece_kind=motion["piece_kind"],
            piece_color=motion["piece_color"]
        )
        await broadcast_to_room(actual_room_id, {"type": "motion", "motion": event.model_dump()})

        # קפיצה מסירה את הכלי מהלוח, ולכן זהו שינוי לוח אמיתי. משדרים מיד
        # ולא ממתינים לתור השידור הבא, כדי שהלקוח יתחיל לצייר את הקשת מיד.
        await broadcast_snapshot(actual_room_id)

    await broadcast_to_room(actual_room_id, {
        "type": "move_log", "kind": "jump", "username": username,
        "color": color, "command": req.command})

    bus.publish(GameEvent.JUMP_MADE, {
        "username": username, "room_id": actual_room_id, "command": req.command})


async def handle_resign(username: str, room_id: str | None) -> None:
    """
    התיבה handle_resign מהתרשים. גם פרישה יזומה וגם resign אוטומטי
    בתום הספירה לאחור של הניתוק (שקופית 5).
    """
    actual_room_id = room_id or _user_rooms.get(username)
    if not actual_room_id:
        return

    winner = manager.opponent_of(actual_room_id, username)
    if not winner:
        return

    await broadcast_to_room(actual_room_id, {
        "type": "game_over",
        "winner": winner,
        "loser": username,
        "reason": "resign",
    })
    bus.publish(GameEvent.GAME_OVER, {
        "winner": winner,
        "loser": username,
        "room_id": actual_room_id,
    })
