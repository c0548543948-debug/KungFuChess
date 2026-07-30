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

from client.bus import subscribers
from client.bus.event_bus import client_bus
from client.bus.events import ClientEvent
from client.network.client_log import log_incoming, log_outgoing, notify
from client.ui.display import Cv2Display
from client.ui.effects import Effects
from client.input.board_mapper import BoardMapper
from client.network.ws_client import WSClient
from client.ui.room_dialog import show_room_dialog, show_room_created, show_room_error
from client.ui.shell_login import login, show_menu
from client.ui.sound_player import SoundPlayer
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
        self.ws = WSClient(on_message=self._on_server_message,
                           on_reconnect=self._resume_payload)

        # הקול: הנגן נרשם ל-bus של הלקוח פעם אחת, וכאן מתחילה
        # התיבה "effects trigger" מהתרשים.
        self.sound = SoundPlayer()
        subscribers.register_all(client_bus, self.sound)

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
            state.login_error = None
            state.rating = data.get("rating", 1200)
            state.token = data.get("token")
            if data.get("message"):
                notify(data["message"])

        elif msg_type == "resume_ok":
            # חזרנו לשרת אחרי נפילת רשת. הזהות והחדר שוחזרו, וספירת
            # ה-resign האוטומטי בוטלה בצד השרת.
            state.rating = data.get("rating", state.rating)
            self.effects.toast("החיבור חודש / Reconnected", 1500)
            notify("החיבור לשרת חודש.")

        elif msg_type == "resume_failed":
            # הטוקן פג או שהשרת אותחל. אין מה לעשות מכאן אוטומטית.
            self.effects.toast("החיבור אבד / Connection lost", 4000)
            notify(f"חיבור מחדש נכשל: {data.get('message')}")

        elif msg_type == "login_failed":
            # רק מסמנים את הכישלון. קודם לכן הורם כאן SystemExit — אבל
            # הפונקציה הזו רצה בת'רד הרשת, ולכן החריגה לא סיימה את התהליך
            # אלא הותירה את הת'רד הראשי תקוע בהמתנה ל-login_ok שלא יגיע.
            state.login_error = data.get("message") or "פרטי התחברות שגויים"

        elif msg_type == "room_created":
            state.set_room(data.get("room_id"), "white")
            state.room_ack = True
            # ההצגה עצמה נעשית ב-run_lobby, בת'רד הראשי — tkinter לא סובל
            # שנוגעים בו מת'רד הרשת.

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
            state.set_players(data.get("white"), data.get("black"),
                              data.get("ratings"))

        elif msg_type == "move_log":
            state.add_move_log(data)
            client_bus.publish(ClientEvent.MOVE_PLAYED, data)

        elif msg_type == "snapshot":
            # apply_snapshot משווה ל-snapshot הקודם ומחזיר מה שהשתנה:
            # לכידות והכתרות. אלה שני האירועים שאין להם הודעה ייעודית.
            for board_event in state.apply_snapshot(data["snapshot"]):
                self._publish_board_event(board_event)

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
            client_bus.publish(ClientEvent.GAME_ENDED, data)

        # השרת תמיד החזיר את הסיבה, והלקוח פשוט זרק אותה בשקט —
        # ולכן מהלך שנדחה נראה כאילו כלום לא קרה.
        elif msg_type in ("move_result", "jump_result"):
            result = data.get("result", {})
            if not result.get("IS_ACCEPTED"):
                self._reject(self._reason_text(result.get("REASON")))

    def _publish_board_event(self, board_event: dict) -> None:
        """מתרגם אירוע שזוהה מהשוואת snapshots לאירוע ב-bus."""
        if board_event["type"] == "capture":
            client_bus.publish(ClientEvent.PIECE_CAPTURED, board_event)
        elif board_event["type"] == "promotion":
            client_bus.publish(ClientEvent.PAWN_PROMOTED, board_event)

    def _reject(self, message: str) -> None:
        """
        משוב על מהלך שנדחה: toast תמיד, וצליל רק לשחקנים.

        צופה לוחץ על הלוח ומקבל דחייה מקומית בכל קליק, ולכן צליל היה
        הופך למטרד. הוא כן רואה את ההודעה על המסך.

        שימי לב שאין כאן כפילות אפשרית: אם ה-ViewModel דחה מקומית,
        כלום לא נשלח לשרת ולכן לא תחזור תשובה. שני המקורות סותרים.
        """
        self.effects.toast(message)
        if not self.state.is_viewer:
            client_bus.publish(ClientEvent.MOVE_REJECTED, {"reason": message})

    @staticmethod
    def _reason_text(reason: str | None) -> str:
        """
        תרגום סיבת הדחייה לעברית. מוצג דרך text_render, שיודע לצייר עברית
        כשיש Pillow ונופל ל-ASCII אחרת — ולכן לכל הודעה יש גם גרסה אנגלית.
        """
        return {
            "NOT YOUR PIECE": "זה לא הכלי שלך / Not your piece",
            "NOT A PLAYER": "צופים אינם משחקים / Viewers cannot play",
            "PIECE IN COOLDOWN": "הכלי בצינון / Piece cooling down",
            "MOTION IN PROGRESS": "הכלי כבר בתנועה / Already moving",
            "GAME OVER": "המשחק הסתיים / Game over",
            "GAME_NOT_FOUND": "המשחק לא נמצא / Game not found",
            "BAD_COMMAND": "פקודה לא תקינה / Bad command",
        }.get(reason, reason or "המהלך נדחה / Move rejected")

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
            self._reject(rejection)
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

    def connect(self) -> None:
        """פותח את החיבור לשרת. נעשה פעם אחת, ללא תלות בניסיונות הלוגין."""
        self.ws.connect(self.server_url)

    def _resume_payload(self) -> dict | None:
        """
        מה לשלוח מיד אחרי התחברות מחדש לשרת.

        רץ בת'רד הרשת, ולכן הוא רק מחזיר את ההודעה ואינו שולח בעצמו.
        בלי טוקן — כלומר אם הרשת נפלה עוד לפני הכניסה — אין מה לשחזר.
        """
        if not self.state.token:
            return None
        return {"type": "resume", "token": self.state.token}

    def try_auth(self, action: str, username: str, password: str,
                 timeout_sec: float = 10.0) -> bool:
        """
        שולח בקשת כניסה או הרשמה וממתין לתשובה.

        action הוא "login" או "register" — שני סוגי הודעה נפרדים בשרת,
        אבל אותה תשובה: login_ok או login_failed.
        """
        state = self.state
        state.login_ok = False
        state.login_error = None
        state.username = username

        self._send({"type": action, "username": username, "password": password})

        deadline = time.time() + timeout_sec
        while not state.login_ok and state.login_error is None:
            if time.time() > deadline:
                state.login_error = "השרת לא הגיב בזמן"
                break
            time.sleep(0.05)

        return state.login_ok

    def login_loop(self) -> bool:
        """
        מבקש פרטי התחברות עד שהם מתקבלים.
        מחזיר False אם המשתמש בחר לצאת.
        """
        while True:
            action, username, password = login()

            if not action:
                return False

            if self.try_auth(action, username, password):
                return True

            notify(f"\nשגיאה: {self.state.login_error}")
            notify("נסי שוב, או בחרי Exit כדי לצאת.\n")

    def run(self) -> None:
        self.connect()

        if not self.login_loop():
            notify("להתראות.")
            self.ws.close()
            return

        # לולאה חיצונית: בסיום משחק אפשר לחזור ללובי ולהתחיל חדש
        while True:
            if not self.run_lobby():
                notify("להתראות.")
                self.ws.close()
                return

            notify("מחכה לשחקן שני...")
            while not self.state.game_started:
                time.sleep(0.1)
            while self.state.snapshot is None:
                time.sleep(0.1)

            if self._renderer is None:
                # טעינת הספרייטים יקרה, ולכן נעשית פעם אחת בלבד
                sprite_manager = SpriteManager(ASSETS_PATH, piece_size=80)
                self._renderer = Renderer(sprite_manager,
                                          board_path=f"{ASSETS_PATH}/board.png",
                                          effects=self.effects)
                # מיפוי הקליקים מקבל את הגאומטריה של תמונת הלוח שנטענה
                # בפועל, ולא ניחוש. עד עכשיו שני הצדדים החזיקו עותק נפרד
                # של אותם מספרים.
                self.mapper.use_geometry(self._renderer.geometry)
                self.display.open(self._on_mouse)

            play_again = self._loop()
            if not play_again:
                break

            self._start_new_game()

        self.ws.close()
        self.display.close()

    def _start_new_game(self) -> None:
        """מאפס את מצב המשחק ומחזיר ללובי, בלי לנתק ובלי לטעון ספרייטים מחדש."""
        self.state.reset_for_new_game()
        self.view_model.clear_selection()
        self.effects.clear_toasts()
        notify("מתחילים משחק חדש.")

    def _loop(self) -> bool:
        """
        מריץ את לולאת הפריימים.
        מחזיר True אם המשתמש ביקש משחק חדש, False אם ביקש לצאת.
        """
        while True:
            # תקלה בפריים בודד לא מפילה את החלון. טיפול המקשים נשאר מחוץ
            # ל-try כדי ש-ESC יעבוד גם אם הציור נכשל שוב ושוב.
            try:
                self._frame()
            except Exception:
                print("[CLIENT] שגיאה בציור פריים — ממשיכים:")
                traceback.print_exc()

            key = self.display.poll_key(16)

            if self.display.was_closed_by_user() or key == 27:
                return False

            # M מחליף השתקה בכל רגע
            if key in (ord("m"), ord("M")):
                is_on = self.sound.toggle_mute()
                self.effects.toast("Sound ON" if is_on else "Sound OFF", 1200)

            # N מתחיל משחק חדש, אבל רק אחרי שהנוכחי נגמר
            if key in (ord("n"), ord("N")) and self.state.is_game_over:
                return True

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