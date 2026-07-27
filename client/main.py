import time
import cv2

from client.shell_login import login, show_menu
from client.network.ws_client import WSClient
from client.input.board_mapper import BoardMapper
from client.input.controller import GameController
from rendering.sprite_manager import SpriteManager
from rendering.renderer import Renderer
from client.deserializer import deserialize_snapshot, build_motion_states
ASSETS_PATH = "rendering/assets"
WINDOW_NAME = "KungFu Chess"

# מצב גלובלי שמתעדכן מהשרת
current_snapshot = None
active_motions = []
_motion_events = []
_game_started = False
_login_ok = False
_login_rating = 1200
_snapshot_received_at_ms = 0
_cooldown_deadlines: dict[str, int] = {}  # piece_id → זמן Unix (ms) שבו ה-cooldown אמור להסתיים

def on_server_message(data: dict):
    global current_snapshot, active_motions, _game_started, _login_ok, _login_rating, _motion_events, _snapshot_received_at_ms, _cooldown_deadlines
    print(f"[CLIENT] קיבלתי: {data}")

    msg_type = data.get("type")

    if msg_type == "login_ok":
        _login_ok = True
        _login_rating = data.get("rating", 1200)

    elif msg_type == "login_failed":
        print(f"שגיאת לוגין: {data.get('message')}")
        import sys
        sys.exit(1)

    elif msg_type == "snapshot":
        recv_ms = int(time.time() * 1000)
        snapshot_data = data["snapshot"]
        # מחשבים deadline לכל כלי
        # לוגיק: אם הcooldown כבר פג (existing <= now) — תמיד מקבלים את הערך החדש
        #         אם הcooldown עדיין פעיל — רק מקטינים (מונע דריפט של game-time)
        for p in snapshot_data.get("pieces", []):
            pid = p["id"]
            new_deadline = recv_ms + p["cooldown"]
            existing = _cooldown_deadlines.get(pid, 0)
            if existing <= recv_ms:
                # cooldown לא היה פעיל — מקבלים את הערך החדש (כולל התחלת cooldown חדש)
                _cooldown_deadlines[pid] = new_deadline
            elif new_deadline < existing:
                # cooldown פעיל, snapshot מראה פחות זמן שנשאר — מקטינים
                _cooldown_deadlines[pid] = new_deadline
            # else: snapshot מראה יותר (game-time drift) — מתעלמים
        current_snapshot = deserialize_snapshot(snapshot_data)
        _snapshot_received_at_ms = recv_ms

    elif msg_type == "motion":
        _motion_events.append(data["motion"])

    elif msg_type == "game_start":
        _game_started = True


def make_mouse_callback(controller: GameController):
    def on_mouse(event, x, y, flags, param):
        if event in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_LBUTTONDBLCLK):
            controller.handle_click(x, y)
    return on_mouse


def main():
    global current_snapshot, active_motions, _motion_events

    # --- שלב 1: לוגין ---
    username, password = login()

    # --- שלב 2: חיבור לשרת ---
    ws = WSClient(on_message=on_server_message)
    ws.connect("ws://localhost:8000/ws")

    # שליחת פרטי לוגין לשרת
    ws.send({"type": "login", "username": username, "password": password})

    # המתנה לאישור מהשרת + קבלת דירוג
    while not _login_ok:
        time.sleep(0.1)

    # --- שלב 3: תפריט ---
    choice = show_menu(username, _login_rating)  # ← משתמשים במה שהגיע מהשרת
    ws.send({"type": choice})

    # --- שלב 4: המתנה לשחקן שני ---
    print("מחכה לשחקן שני...")
    while not _game_started:
        time.sleep(0.1)

    while current_snapshot is None:
        time.sleep(0.1)

    # --- שלב 5: אתחול רכיבי view (רק אחרי שהמשחק התחיל!) ---
    sprite_manager = SpriteManager(ASSETS_PATH, piece_size=80)
    renderer = Renderer(sprite_manager, board_path=f"{ASSETS_PATH}/board.png")
    mapper = BoardMapper()
    controller = GameController(
        ws_client=ws,
        board_mapper=mapper,
        get_snapshot=lambda: current_snapshot
    )

    cv2.namedWindow(WINDOW_NAME)
    cv2.setMouseCallback(WINDOW_NAME, make_mouse_callback(controller))

    # --- שלב 6: לולאת 16ms ---
    while True:
        if current_snapshot is None:
            cv2.waitKey(16)
            continue

        current_time_ms = int(time.time() * 1000)

        active_motions, _motion_events = build_motion_states(
            _motion_events, current_time_ms, current_snapshot
        )

        # מעדכנים cooldown_remaining לכל כלי לפי deadline אמיתי
        # (מונע איפוס מעלה כשsnapshot חדש מגיע בגלל כלי אחר)
        for piece in current_snapshot.board.get_all_pieces():
            deadline = _cooldown_deadlines.get(piece.id, 0)
            piece.cooldown_remaining = max(0, deadline - current_time_ms)

        selected_pos = controller.selected_position
        canvas = renderer.render(
            current_snapshot,
            active_motions,
            current_time_ms,
            selected_pos=selected_pos,
            elapsed_since_snapshot_ms=0  # cooldown כבר מחושב ישירות ב-piece.cooldown_remaining
        )

        cv2.imshow(WINDOW_NAME, canvas.img)

        key = cv2.waitKey(16) & 0xFF
        if key == 27:
            break
        if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()