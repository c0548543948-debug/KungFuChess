"""
ClientState — התיבה "Local state" מהתרשים.

מרכז את כל המצב שהיה פזור ב-15 משתנים גלובליים ב-client/main.py:
לוח, כלים בתנועה, cooldowns, סטטוס וסשן, מצב חדר ושגיאות.

למה זה חשוב מעבר לסדר: הרנדרר קיבל קודם snapshot גולמי ורשימת תנועות
נפרדת, והיה צריך ליישב ביניהם תוך כדי ציור. שם בדיוק ישבו הבאגים של
הקפיצה השטוחה ושל הכלי הנעלם. כשיש אובייקט מצב אחד, מה שהמסך מצייר
הוא תמיד מה שהמצב אומר.
"""
import time

from client.network.deserializer import deserialize_snapshot, build_motion_states


class ClientState:
    def __init__(self):
        # --- סשן ---
        self.username: str | None = None
        self.login_ok: bool = False
        self.login_error: str | None = None
        self.rating: int = 1200
        # הטוקן החתום שהתקבל בכניסה. נשמר בזיכרון בלבד ומשמש רק
        # להתחברות מחדש אחרי נפילת רשת — ראה ClientApp._resume_payload.
        self.token: str | None = None

        # --- חדר ---
        self.room_id: str | None = None
        self.room_role: str | None = None      # "white" / "black" / "viewer"
        self.room_ack: bool = False            # השרת ענה על create/join
        self.room_error: str | None = None
        self.last_room_error: str | None = None

        # --- לוח ותנועה ---
        self.snapshot = None
        self.snapshot_received_at_ms: int = 0
        self.motion_events: list = []
        self.active_motions: list = []

        # מיפוי piece_id -> kind מה-snapshot האחרון, לזיהוי הכתרות.
        # מזהי הכלים יציבים לכל אורך המשחק, ולכן שינוי סוג של מזהה קיים
        # יכול לנבוע רק מהכתרת רגלי.
        self._piece_kinds: dict = {}

        # --- שחקנים וניקוד ---
        self.white_player: str | None = None
        self.black_player: str | None = None
        self.ratings: dict = {"white": None, "black": None}
        self.move_log: list[dict] = []

        # --- סטטוס משחק ---
        self.game_started: bool = False
        self.game_over_info: dict | None = None
        self.match_failed: str | None = None

    # ------------------------------------------------------------------ #
    #  עדכונים מהשרת                                                       #
    # ------------------------------------------------------------------ #

    def apply_snapshot(self, snapshot_data: dict) -> list:
        """
        קולט snapshot חדש ומחזיר רשימת אירועים שזוהו מההשוואה לקודם.

        כל אירוע הוא dict עם מפתח "type" שערכו "capture" או "promotion".
        ה-ClientApp הוא זה שמפרסם אותם ל-bus; כאן רק מזהים.
        """
        is_first = self.snapshot is None
        previous_captured = self.captured_value()
        previous_kinds = self._piece_kinds

        self.snapshot = deserialize_snapshot(snapshot_data)
        self.snapshot_received_at_ms = int(time.time() * 1000)
        self._piece_kinds = {p.id: p.kind
                             for p in self.snapshot.board.get_all_pieces()}

        # ב-snapshot הראשון אין למה להשוות. חשוב במיוחד לצופה שנכנס
        # באמצע משחק: מונה האכילות שלו מתחיל גבוה, ובלי התנאי הזה הוא
        # היה שומע צליל לכידה ברגע ההצטרפות.
        if is_first:
            return []

        return self._detect_events(previous_captured, previous_kinds)

    def _detect_events(self, previous_captured: dict, previous_kinds: dict) -> list:
        """משווה בין שני snapshots ומחזיר את מה שהשתנה."""
        events = []

        # --- לכידה: מונה האכילות של השרת עלה ---
        current_captured = self.captured_value()
        for color in ("white", "black"):
            gained = current_captured[color] - previous_captured[color]
            if gained > 0:
                events.append({"type": "capture",
                               "color": color,      # מי אכל
                               "value": gained})

        # --- הכתרה: כלי שהיה רגלי מופיע כסוג אחר ---
        for piece in self.snapshot.board.get_all_pieces():
            if previous_kinds.get(piece.id) == "pawn" and piece.kind != "pawn":
                events.append({"type": "promotion",
                               "piece_id": piece.id,
                               "color": piece.color,
                               "kind": piece.kind})

        return events

    def add_motion(self, event: dict) -> None:
        self.motion_events.append(event)

    def set_room(self, room_id: str | None, role: str | None) -> None:
        if room_id:
            self.room_id = room_id
        if role:
            self.room_role = role

    def set_players(self, white: str | None, black: str | None,
                    ratings: dict | None = None) -> None:
        """שמות הצדדים והדירוגים שלהם, כפי שהגיעו ב-game_start."""
        self.white_player = white or self.white_player
        self.black_player = black or self.black_player
        if ratings:
            self.ratings = {"white": ratings.get("white"),
                            "black": ratings.get("black")}

    def add_move_log(self, entry: dict) -> None:
        """מוסיף שורה ללוג המהלכים המוצג על המסך."""
        self.move_log.append({
            "n": len(self.move_log) + 1,
            "username": entry.get("username"),
            "color": entry.get("color"),
            "command": entry.get("command", ""),
            "kind": entry.get("kind", "move"),
        })

    def reset_for_new_game(self) -> None:
        """
        מנקה את מצב המשחק לקראת משחק חדש, ומשאיר את פרטי הסשן
        (שם משתמש, דירוג, חיבור) על כנם.
        """
        self.room_id = None
        self.room_role = None
        self.room_ack = False
        self.room_error = None
        self.last_room_error = None

        self.snapshot = None
        self.snapshot_received_at_ms = 0
        self.motion_events = []
        self.active_motions = []
        self._piece_kinds = {}

        self.white_player = None
        self.black_player = None
        self.ratings = {"white": None, "black": None}
        self.move_log = []

        self.game_started = False
        self.game_over_info = None
        self.match_failed = None

    def fail_room(self, message: str) -> None:
        self.room_error = message
        self.last_room_error = message
        self.room_ack = True

    def consume_room_ack(self) -> bool:
        """
        קורא את תשובת השרת על create/join ומאפס אותה.
        מחזיר True אם הפעולה הצליחה.
        """
        ok = self.room_ack and self.room_error is None
        self.room_ack = False
        self.room_error = None
        return ok

    # ------------------------------------------------------------------ #
    #  מצב נגזר לצורך ציור                                                 #
    # ------------------------------------------------------------------ #

    def tick(self, now_ms: int) -> None:
        """
        מעדכן את התנועות הפעילות לנקודת הזמן הנוכחית.
        נקרא פעם אחת לכל פריים, לפני הציור.
        """
        if self.snapshot is None:
            return
        self.active_motions, self.motion_events = build_motion_states(
            self.motion_events, now_ms, self.snapshot
        )

    def elapsed_since_snapshot_ms(self, now_ms: int) -> int:
        """
        כמה זמן עבר מאז ה-snapshot האחרון. הרנדרר מחסיר את זה מה-cooldown
        כדי שהמד יירד ברציפות ולא בקפיצות של 100ms בין שידורים.
        """
        return max(0, now_ms - self.snapshot_received_at_ms)

    @property
    def board(self):
        return self.snapshot.board if self.snapshot else None

    @property
    def my_color(self) -> str | None:
        """הצבע שלי, או None אם אני צופה."""
        return self.room_role if self.room_role in ("white", "black") else None

    @property
    def is_viewer(self) -> bool:
        return self.room_role == "viewer"

    # ערך הכלים לחישוב ניקוד חומרי
    PIECE_VALUES = {"pawn": 1, "knight": 3, "bishop": 3,
                    "rook": 5, "queen": 9, "king": 0}

    # ערך צבא שלם: 8x1 + 2x3 + 2x3 + 2x5 + 9 = 39. המלך שווה 0 כי הוא
    # אינו נאכל לצורך ניקוד אלא מסיים את המשחק.
    FULL_ARMY = 39

    def remaining_material(self) -> dict:
        """סכום הכלים שנותרו לכל צד על הלוח. מתחיל ב-39 ויורד."""
        remaining = {"white": 0, "black": 0}
        if self.board is None:
            return remaining
        for piece in self.board.get_all_pieces():
            if piece.color in remaining:
                remaining[piece.color] += self.PIECE_VALUES.get(piece.kind, 0)
        return remaining

    def captured_value(self) -> dict:
        """
        ערך הכלים שכל צד אכל מהיריב, כפי שנספר בשרת.
        הצבע הוא של האוכל: captured["white"] = מה שלבן לקח משחור.
        """
        if self.snapshot is None:
            return {"white": 0, "black": 0}
        captured = getattr(self.snapshot, "captured", None) or {}
        return {"white": captured.get("white", 0),
                "black": captured.get("black", 0)}

    def material(self) -> dict:
        """
        הניקוד המוצג: כל צד מתחיל ב-39 ויורד בערך כל כלי שנאכל לו.

        מחושב מתוך מונה האכילות של השרת ולא מהכלים שעל הלוח, וזה חשוב:
        הכתרת רגלי הופכת כלי ששווה 1 לכלי ששווה 9, כך שספירה מהלוח הייתה
        מטפסת מעל 39 ומייצרת ערכים לא הגיוניים. כאן הניקוד יורד אך ורק
        בעקבות אכילות בפועל, ולכן לעולם אינו עולה על 39 ואינו יורד מתחת ל-0.
        """
        taken = self.captured_value()
        return {
            "white": max(0, self.FULL_ARMY - taken["black"]),   # מה שנלקח מלבן
            "black": max(0, self.FULL_ARMY - taken["white"]),   # מה שנלקח משחור
        }

    @property
    def is_game_over(self) -> bool:
        if self.game_over_info is not None:
            return True
        return bool(self.snapshot and self.snapshot.game_over)

    @property
    def winner(self) -> str | None:
        if self.game_over_info:
            return self.game_over_info.get("winner")
        return self.snapshot.winner if self.snapshot else None