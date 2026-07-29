"""
ViewModel — התיבה "UI logic" מהתרשים.

אחראי על: בחירה, יעדים חוקיים, יעדי קפיצה וולידציה רכה.

עד עכשיו התיבה הזו לא הייתה קיימת. כל קליק נשלח לשרת, והתשובה
(move_result עם סיבת הדחייה) נזרקה בשקט — כך שמהלך לא חוקי פשוט
"לא קרה" בלי שום משוב.

שני חצאים של הפיצ'ר הזה כבר היו כתובים ומעולם לא חוברו:
    GameEngine.get_valid_moves   — הוגדר, אף אחד לא קרא לו
    Renderer._draw_valid_move    — הוגדר, אף אחד לא העביר לו כלום

והתגלית שמייעלת הכול: פונקציות החוקים של המנוע עובדות ישירות על
ה-BoardView של הלקוח. הן דורשות get_piece_at, is_in_bounds, width/height
ו-piece.cell/color/kind — ולכל אלה יש מקבילה מדויקת ב-BoardView וב-PieceView.
כלומר אין צורך לשכפל שום לוגיקת שחמט לצד הלקוח.

חשוב: הסינון כאן הוא לחוויית משתמש בלבד. השרת מאמת הכול מחדש, כולל
בעלות על הכלי. לעולם לא סומכים על הלקוח.
"""
from engine.model.position import Position
from engine.rules.movement_rules import MOVEMENT_RULES

# המרה מאינדקס עמודה לאות, ומיפוי סוג/צבע לקידומת הפקודה (שקופית 2)
COL_TO_LETTER = "abcdefgh"

# גובה הלוח, לצורך המרה בין אינדקס שורה לדרגה בסימון שחמט.
# מערך ומסך סופרים שורות מלמעלה למטה (שורה 0 למעלה), ואילו בשחמט
# דרגה 1 היא התחתונה. לכן ההמרה היא BOARD_HEIGHT - row ולא row + 1.
BOARD_HEIGHT = 8
KIND_TO_LETTER = {"king": "K", "queen": "Q", "rook": "R",
                  "bishop": "B", "knight": "N", "pawn": "P"}
COLOR_TO_LETTER = {"white": "W", "black": "B"}


class ViewModel:
    def __init__(self, state):
        self._state = state
        self._selected: Position | None = None

    # ------------------------------------------------------------------ #
    #  בחירה                                                               #
    # ------------------------------------------------------------------ #

    @property
    def selected(self) -> Position | None:
        return self._selected

    def clear_selection(self) -> None:
        self._selected = None

    def can_select(self, piece) -> bool:
        """
        האם מותר לי לבחור את הכלי הזה?
        רק כלי בצבע שלי, ורק אם אינו בצינון. צופה לא בוחר כלום.
        """
        if piece is None or self._state.is_viewer:
            return False
        if self._state.my_color and piece.color != self._state.my_color:
            return False
        return piece.cooldown_remaining <= 0

    # ------------------------------------------------------------------ #
    #  יעדים חוקיים                                                        #
    # ------------------------------------------------------------------ #

    def legal_targets(self) -> list:
        """
        היעדים החוקיים של הכלי הנבחר. רשימה ריקה אם אין בחירה.
        משתמש בחוקי המנוע ישירות על ה-BoardView של הלקוח.
        """
        board = self._state.board
        if self._selected is None or board is None:
            return []

        piece = board.get_piece_at(self._selected)
        if piece is None or piece.cooldown_remaining > 0:
            return []

        rule = MOVEMENT_RULES.get(piece.kind)
        if rule is None:
            return []

        try:
            return list(rule(board, piece))
        except Exception:
            # חוקי המנוע מניחים לוח תקין; snapshot חלקי לא יפיל את הציור
            return []

    def is_legal_target(self, pos: Position) -> bool:
        return any(t.row == pos.row and t.col == pos.col for t in self.legal_targets())

    # ------------------------------------------------------------------ #
    #  טיפול בקליק                                                         #
    # ------------------------------------------------------------------ #

    def on_click(self, pos: Position, is_double: bool) -> tuple[dict | None, str | None]:
        """
        מעבד קליק ומחזיר (הודעה לשליחה, הודעת דחייה למשתמש).
        שניהם עשויים להיות None — למשל כשהקליק רק שינה בחירה.
        """
        board = self._state.board
        if board is None or not board.is_in_bounds(pos):
            self._selected = None
            return None, None

        if self._state.is_viewer:
            return None, "צופים אינם משחקים"

        clicked = board.get_piece_at(pos)

        # --- דאבל-קליק על כלי שלי = קפיצה ---
        if is_double and clicked is not None:
            if not self.can_select(clicked):
                return None, self._why_not(clicked)
            self._selected = None
            return self._build_jump(clicked, pos), None

        # --- אין בחירה: מנסים לבחור ---
        if self._selected is None:
            if clicked is None:
                return None, None
            if not self.can_select(clicked):
                return None, self._why_not(clicked)
            self._selected = pos
            return None, None

        source = self._selected
        source_piece = board.get_piece_at(source)

        # --- קליק חוזר על אותה משבצת = קפיצה ---
        if pos.row == source.row and pos.col == source.col:
            self._selected = None
            if source_piece is None:
                return None, None
            return self._build_jump(source_piece, source), None

        # --- קליק על כלי אחר שלי = החלפת בחירה ---
        if clicked is not None and self.can_select(clicked):
            self._selected = pos
            return None, None

        # --- ולידציה רכה: לא שולחים מהלך שברור שאינו חוקי ---
        if not self.is_legal_target(pos):
            self._selected = None
            return None, "מהלך לא חוקי"

        self._selected = None
        return self._build_move(source_piece, source, pos), None

    def _why_not(self, piece) -> str | None:
        """הסבר קצר למה אי אפשר לבחור את הכלי."""
        if self._state.my_color and piece.color != self._state.my_color:
            return "זה לא הכלי שלך"
        if piece.cooldown_remaining > 0:
            return "הכלי בצינון"
        return None

    # ------------------------------------------------------------------ #
    #  בניית פקודות בפורמט WQe2e5 (שקופית 2)                                #
    # ------------------------------------------------------------------ #

    @staticmethod
    def pos_to_str(pos: Position) -> str:
        """
        ממיר Position לסימון שחמט תקני.

        שורה 0 במערך היא הצד השחור (השורה העליונה ב-initial_board.csv),
        ובשחמט זו דרגה 8. לכן מחסרים ולא מוסיפים.
        קודם לכן היה כאן row + 1, מה שהפך את הלוח: 'e2' התייחס לרגלי
        שחור, ו-'a1' לצריח שחור.
        """
        return COL_TO_LETTER[pos.col] + str(BOARD_HEIGHT - pos.row)

    @staticmethod
    def _prefix(piece) -> str:
        return COLOR_TO_LETTER.get(piece.color, "") + KIND_TO_LETTER.get(piece.kind, "")

    def _build_move(self, piece, source: Position, target: Position) -> dict:
        return {
            "type": "move",
            "command": self._prefix(piece) + self.pos_to_str(source) + self.pos_to_str(target),
        }

    def _build_jump(self, piece, pos: Position) -> dict:
        return {
            "type": "jump",
            "command": self._prefix(piece) + self.pos_to_str(pos),
        }
