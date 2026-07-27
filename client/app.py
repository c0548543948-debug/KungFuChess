"""
ClientApp — התיבה "UI coordinator" מהתרשים.

מחזיק את החוטים יחד: פעולות לובי, קליקים על הלוח, מהלך/קפיצה והפעלת
אפקטים. כל אלה היו מפוזרים ב-client/main.py לצד 15 משתנים גלובליים.

זרימת פריט אחד של קלט:
    קליק -> BoardMapper -> ViewModel -> WsClient -> שרת
    שרת -> WsClient -> ClientState -> BoardRenderer + Cv2Display
"""
import time
import traceback

import cv2

from client.client_log import log_incoming, log_outgoing, notify
from client.display import Cv2Display
from client.effects import Effects
from client.input.board_mapper import BoardMapper
from client.network.ws_client import WSClient
from client.room_dialog import show_room_dialog, show_room_created, show_room_error
from client.shell_login import show_menu
from client.state import ClientState
from client.view_model import ViewModel
from rendering.renderer import Renderer
from rendering.sprite_manager import SpriteManager

ASSETS_PATH = "rendering/assets"
DOUBLE_CLICK_THRESHOLD_SEC = 0.35


class ClientApp:
    def __init__(self, server_url: str = "ws://localhost:8000/ws"):
        self.server_url = server_url
        self.state = ClientState()
        self.view_model = ViewModel(self.state)
        self.effects = Effects()
        self.display = Cv2Display()
        self.mapper = BoardMapper()
        self.ws = WSClient(on_message=self._on_server_message)

        self._renderer: Renderer | None = None
        self._last_click_time = 0.0
        self._last_click_pos = None

    # ------------------------------------------------------------------ #
    #  הודעות מהשרת                                                        #
    # ------------------------------------------------------------------ #

    def _on_server_message(self, data: dict) -> None:
        log_incoming(data)
        msg_type = data.get("type")
        state = self.state

        if msg_type == "login_ok":
            state.login_ok = True
            state.rating = data.get("rating", 1200)

        elif msg_type == "login_failed":
            notify(f"שגיאת לוגין: {data.get('message')}")
            raise SystemExit(1)

        elif msg_type == "room_created":
            state.set_room(data.get("room_id"), "white")
            state.room_ack = True

        elif msg_type == "room_joined":
            state.set_room(data.get("room_id"), data.get("role", "black"))
            state.room_ack = True
            notify(f"הצטרפת לחדר {state.room_id} בתור {state.room_role}")

        elif msg_type == "room_error":
            state.fail_room(data.get("message", "שגיאה בחדר"))

        elif msg_type == "waiting":
            notify("מחפש יריב מתאים...")

        elif msg_type == "match_not_found":
            state.match_failed = data.get("message", "לא נמצא יריב")

        elif msg_type == "game_start":
            state.game_started = True
            state.set_room(data.get("room_id"), data.get("color"))

        elif msg_type == "snapshot":
            state.apply_snapshot(data["snapshot"])

        elif msg_type == "motion":
            state.add_motion(data["motion"])

        elif msg_type == "opponent_disconnected":
            self.effects.toast(f"היריב התנתק - {data.get('seconds_left')}", 1200)

        elif msg_type == "game_over":
            state.game_over_info = {
                "winner": data.get("winner"),
                "loser": data.get("loser"),
                "reason": data.get("reason"),
            }
            notify(f"המשחק הסתיים. מנצח: {data.get('winner')} ({data.get('reason')})")

        # השרת תמיד החזיר את הסיבה, והלקוח פשוט זרק אותה בשקט —
        # ולכן מהלך שנדחה נראה כאילו כלום לא קרה.
        elif msg_type in ("move_result", "jump_result"):
            result = data.get("result", {})
            if not result.get("IS_ACCEPTED"):
                self.effects.toast(self._reason_text(result.get("REASON")))

    @staticmethod
    def _reason_text(reason: str | None) -> str:
        return {
            "NOT YOUR PIECE": "זה לא הכלי שלך",
            "NOT A PLAYER": "צופים אינם משחקים",
            "PIECE IN COOLDOWN": "הכלי בצינון",
            "MOTION IN PROGRESS": "הכלי כבר בתנועה",
            "GAME OVER": "המשחק הסתיים",
            "GAME_NOT_FOUND": "המשחק לא נמצא",
            "BAD_COMMAND": "פקודה לא תקינה",
        }.get(reason, reason or "המהלך נדחה")

    # ------------------------------------------------------------------ #
    #  קלט                                                                 #
    # ------------------------------------------------------------------ #

    def _on_mouse(self, event, x, y, flags, param) -> None:
        if event not in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_LBUTTONDBLCLK):
            return
        if self.state.board is None:
            return

        pos = self.mapper.to_board_position(x, y)
        now = time.time()
        is_double = (self._last_click_pos == pos
                     and now - self._last_click_time < DOUBLE_CLICK_THRESHOLD_SEC)
        self._last_click_time, self._last_click_pos = now, pos

        message, rejection = self.view_model.on_click(pos, is_double)

        if rejection:
            self.effects.toast(rejection)
        if message:
            self.ws.send(message)
            log_outgoing(message)

    # ------------------------------------------------------------------ #
    #  לובי                                                                #
    # ------------------------------------------------------------------ #

    def _send(self, message: dict) -> None:
        self.ws.send(message)
        log_outgoing(message)

    def run_lobby(self) -> bool:
        """מחזיר True אם נכנסנו למשחק, False אם המשתמש ביטל."""
        state = self.state

        while True:
            choice = show_menu(state.username, state.rating)

            if choice == "play":
                state.match_failed = None
                self._send({"type": "play"})
                while not state.game_started and state.match_failed is None:
                    time.sleep(0.1)
                if state.game_started:
                    return True
                continue

            action, room_id = show_room_dialog()
            if action == "cancel":
                continue

            if action == "create":
                self._send({"type": "room", "action": "create"})
                if self._wait_for_room_ack():
                    show_room_created(state.room_id)
                    return True
            else:
                self._send({"type": "room", "action": "join", "room_id": room_id})
                if self._wait_for_room_ack():
                    return True

            show_room_error(state.last_room_error or "הפעולה נכשלה")

    def _wait_for_room_ack(self, timeout_sec: float = 5.0) -> bool:
        deadline = time.time() + timeout_sec
        while not self.state.room_ack and time.time() < deadline:
            time.sleep(0.05)

        if not self.state.room_ack:
            self.state.last_room_error = "השרת לא הגיב בזמן"
            return False
        return self.state.consume_room_ack()

    # ------------------------------------------------------------------ #
    #  הרצה                                                                #
    # ------------------------------------------------------------------ #

    def connect_and_login(self, username: str, password: str) -> None:
        self.state.username = username
        self.ws.connect(self.server_url)
        self._send({"type": "login", "username": username, "password": password})
        while not self.state.login_ok:
            time.sleep(0.1)

    def run(self, username: str, password: str) -> None:
        self.connect_and_login(username, password)

        if not self.run_lobby():
            notify("להתראות.")
            return

        notify("מחכה לשחקן שני...")
        while not self.state.game_started:
            time.sleep(0.1)
        while self.state.snapshot is None:
            time.sleep(0.1)

        sprite_manager = SpriteManager(ASSETS_PATH, piece_size=80)
        self._renderer = Renderer(sprite_manager,
                                  board_path=f"{ASSETS_PATH}/board.png",
                                  effects=self.effects)
        self.display.open(self._on_mouse)

        try:
            self._loop()
        finally:
            self.display.close()

    def _loop(self) -> None:
        while True:
            # תקלה בפריים בודד לא מפילה את החלון. טיפול המקשים נשאר מחוץ
            # ל-try כדי ש-ESC יעבוד גם אם הציור נכשל שוב ושוב.
            try:
                self._frame()
            except Exception:
                print("[CLIENT] שגיאה בציור פריים — ממשיכים:")
                traceback.print_exc()

            key = self.display.poll_key(16)
            if key == 27 or self.display.was_closed_by_user():
                break

    def _frame(self) -> None:
        state = self.state
        if state.snapshot is None:
            return

        now_ms = int(time.time() * 1000)
        state.tick(now_ms)

        canvas = self._renderer.render(
            state.snapshot,
            state.active_motions,
            now_ms,
            selected_pos=self.view_model.selected,
            valid_moves=self.view_model.legal_targets(),
            elapsed_since_snapshot_ms=state.elapsed_since_snapshot_ms(now_ms),
        )

        self.display.show(canvas, state, self.effects.active_toasts(now_ms))
