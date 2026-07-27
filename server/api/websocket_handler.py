import json
import time
from fastapi import WebSocket
from server.bus.event_bus import bus
from server.bus.events import GameEvent
from server.schemas.auth_schemas import LoginRequest, LoginResponse
from server.schemas.game_schemas import MoveRequest, MoveEvent, JumpEvent
from server.schemas.room_schemas import RoomState
from server.services import auth_service, game_service, matchmaking_service, room_service
from server.db.user_repository import get_rating
from server.serializer import serialize_snapshot

_connections: dict[str, WebSocket] = {}
_user_rooms: dict[str, str] = {}  # username → room_id


async def send(ws: WebSocket, data: dict):
    await ws.send_json(data)


async def broadcast_to_room(room_id: str, data: dict):
    """
    שולח הודעה זהה לכל מי שנמצא בחדר.

    ws.send_json מריץ json.dumps מחדש עבור כל נמען. כשהשידור היה נדיר
    זה לא הורגש, אבל עכשיו יש snapshot כל 100ms — ועם צופים בחדר זו
    סריאליזציה חוזרת של אותו מבנה שוב ושוב. מסרלזים פעם אחת ושולחים טקסט.
    """
    room = room_service.get_room_by_id(room_id)
    if not room:
        return

    payload = json.dumps(data)
    players = [room["white"], room["black"]] + room["viewers"]
    for username in players:
        if username:
            ws = _connections.get(username)
            if ws:
                await ws.send_text(payload)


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
            elif msg_type == "play":
                room_id = await handle_play(ws, username)
            elif msg_type == "room":
                room_id = await handle_room(ws, username, data)
            elif msg_type == "move":
                await handle_move(ws, username, room_id, data)
            elif msg_type == "jump":
                await handle_jump(ws, username, room_id, data)

    except Exception:
        pass

    finally:
        if username:
            _connections.pop(username, None)
            bus.publish(GameEvent.PLAYER_DISCONNECTED, {
                "username": username,
                "room_id": room_id
            })


async def handle_login(ws: WebSocket, data: dict):
    req = LoginRequest.model_validate(data)
    result = auth_service.login(req.username, req.password)
    response = LoginResponse(**result)

    if not response.success:
        await send(ws, {"type": "login_failed", "message": response.message})
        return None, None

    _connections[req.username] = ws
    await send(ws, {"type": "login_ok", "rating": response.rating})
    bus.publish(GameEvent.PLAYER_CONNECTED, {"username": req.username})
    return req.username, None


async def handle_play(ws: WebSocket, username: str):
    rating = get_rating(username)
    opponent = matchmaking_service.find_match(username, rating)

    if opponent:
        matchmaking_service.remove_from_queue(opponent)
        room = room_service.create_match_room(opponent, username)
        room_id = room["room_id"]
        game_service.create_game(room_id)
        snapshot = serialize_snapshot(game_service.get_snapshot(room_id))

        _user_rooms[username] = room_id
        _user_rooms[opponent] = room_id

        await send(ws, {"type": "game_start", "room_id": room_id, "color": "black"})
        await send(ws, {"type": "snapshot", "snapshot": snapshot})

        opponent_ws = _connections.get(opponent)
        if opponent_ws:
            await send(opponent_ws, {"type": "game_start", "room_id": room_id, "color": "white"})
            await send(opponent_ws, {"type": "snapshot", "snapshot": snapshot})

        return room_id
    else:
        matchmaking_service.add_to_queue(username, rating)
        await send(ws, {"type": "waiting"})
        return None


async def handle_room(ws: WebSocket, username: str, data: dict):
    action = data.get("action")

    if action == "create":
        room = room_service.create_new_room(username)
        room_id = room["room_id"]
        game_service.create_game(room_id)
        await send(ws, {"type": "room_created", "room_id": room_id})
        return room_id

    elif action == "join":
        room_id = data.get("room_id")
        room = room_service.join_existing_room(room_id, username)

        if room is None:
            await send(ws, {"type": "room_error", "message": "חדר לא קיים"})
            return None

        await send(ws, {"type": "room_joined", "room_id": room_id})

        if room["black"] == username:
            snapshot = serialize_snapshot(game_service.get_snapshot(room_id))
            white_ws = _connections.get(room["white"])
            if white_ws:
                await send(white_ws, {"type": "game_start", "color": "white"})
                await send(white_ws, {"type": "snapshot", "snapshot": snapshot})
            await send(ws, {"type": "game_start", "color": "black"})
            await send(ws, {"type": "snapshot", "snapshot": snapshot})

        return room_id

    return None


async def handle_move(ws: WebSocket, username: str, room_id: str, data: dict):
    req = MoveRequest.model_validate(data)
    actual_room_id = room_id or _user_rooms.get(username)
    result = game_service.handle_move(actual_room_id, req.command)
    await send(ws, {"type": "move_result", "result": result})

    if result["IS_ACCEPTED"]:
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
        bus.publish(GameEvent.MOVE_MADE, {"username": username, "room_id": actual_room_id, "command": req.command})


async def handle_jump(ws: WebSocket, username: str, room_id: str, data: dict):
    req = MoveRequest.model_validate(data)
    actual_room_id = room_id or _user_rooms.get(username)
    result = game_service.handle_jump(actual_room_id, req.command)
    await send(ws, {"type": "jump_result", "result": result})

    if result["IS_ACCEPTED"]:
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

            # קפיצה מסירה את הכלי מהלוח, ולכן זהו שינוי לוח אמיתי.
            # משדרים snapshot מיד ולא ממתינים לתור השידור הבא, כדי שהלקוח
            # יידע תוך פחות ממילישנייה שהכלי באוויר ויתחיל לצייר את הקשת.
            snapshot = game_service.get_snapshot(actual_room_id)
            if snapshot:
                await broadcast_to_room(actual_room_id, {
                    "type": "snapshot",
                    "snapshot": serialize_snapshot(snapshot)
                })
        bus.publish(GameEvent.JUMP_MADE, {"username": username, "room_id": actual_room_id, "command": req.command})