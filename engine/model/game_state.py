from engine.model.board import Board

# ערך הכלים לצורך ניקוד. המלך שווה 0 — הוא אינו נספר כשלל אלא מסיים משחק.
PIECE_VALUES = {"pawn": 1, "knight": 3, "bishop": 3,
                "rook": 5, "queen": 9, "king": 0}


class GameState:
    def __init__(self, board: Board):
        self.board: Board = board
        self.game_over: bool = False
        self.winner: str | None = None  # יכול להיות "white", "black" או None

        # ערך הכלים שכל צד אכל מהיריב. הצבע הוא של *האוכל*.
        #
        # למה זה נספר כאן ולא מחושב מהלוח: הלקוח ניסה קודם לגזור את זה
        # לפי FULL_ARMY פחות מה שנשאר ליריב, וזה נשבר בהכתרת רגלי —
        # רגלי (1) שהופך למלכה (9) מוסיף 8 נקודות ללוח, ואז החישוב יוצא
        # שלילי. מבחוץ אי אפשר להבחין בין "הרגלי הוכתר" ל"הרגלי נאכל";
        # רק כאן, ברגע ההסרה, ההבדל ידוע בוודאות.
        self.captured: dict = {"white": 0, "black": 0}

    def record_capture(self, victim) -> None:
        """מתעד אכילה של כלי. נקרא מהארביטר בכל נקודה שבה כלי מוסר מהלוח."""
        captor = "black" if victim.color == "white" else "white"
        self.captured[captor] += PIECE_VALUES.get(victim.kind, 0)

    def clone(self) -> 'GameState':
        """מייצר עותק נפרד ועמוק של המצב (Snapshot) באופן בטוח לחלוטין"""
        # 1. שכפול עמוק של הלוח באמצעות מתודת ה-clone שלו
        cloned_board = self.board.clone()

        # 2. יצירת אובייקט GameState חדש עם הלוח המשוכפל והעתקת המשתנים
        new_state = GameState(cloned_board)
        new_state.game_over = self.game_over
        new_state.winner = self.winner
        new_state.captured = dict(self.captured)

        return new_state
