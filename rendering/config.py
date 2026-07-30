"""
גאומטריית הלוח — מקור אמת יחיד.

עד היום המספרים האלה ישבו בשני מקומות: כאן, ובנפרד ב-
client/input/board_mapper.py. אחד מהם מצייר את הכלים והשני ממפה
קליקים למשבצות, ולכן פער ביניהם היה גורם לכך שהכלים נראים במקום אחד
והקליקים נוחתים במקום אחר — בלי ששום דבר על המסך ייראה שבור.

היה גם פער עמוק יותר: ה-renderer חישב את גודל התא מממדי תמונת הלוח
בפועל, ואילו ה-mapper הניח 822×828 קבוע. החלפת תמונת הלוח בגודל אחר
הייתה מזיזה את הציור ומשאירה את הקליקים במקום.
"""

PIECE_SIZE = 80

# גבול דקורטיבי בתמונת הלוח: 2px משמאל, 6px מלמעלה.
BOARD_OFFSET_X = 2
BOARD_OFFSET_Y = 6

# ממדי תמונת הלוח שבתיקיית assets. משמשים כברירת מחדל בלבד —
# מי שיש בידיו את התמונה הטעונה מעביר את הממדים האמיתיים.
BOARD_IMAGE_WIDTH = 822
BOARD_IMAGE_HEIGHT = 828

BOARD_COLUMNS = 8
BOARD_ROWS = 8


class BoardGeometry:
    """
    ממיר בין פיקסלים למשבצות. שני הצדדים — ציור ומיפוי קליקים —
    חייבים להשתמש באותו מופע, או לפחות באותם מספרים.
    """

    def __init__(self, image_width: int = BOARD_IMAGE_WIDTH,
                 image_height: int = BOARD_IMAGE_HEIGHT):
        self.offset_x = BOARD_OFFSET_X
        self.offset_y = BOARD_OFFSET_Y
        self.cell_w = (image_width - BOARD_OFFSET_X) / BOARD_COLUMNS   # ≈ 102.5
        self.cell_h = (image_height - BOARD_OFFSET_Y) / BOARD_ROWS     # ≈ 102.75

    def to_cell(self, x: int, y: int) -> tuple[int, int]:
        """פיקסלים על המסך → (row, col)."""
        col = int((x - self.offset_x) / self.cell_w)
        row = int((y - self.offset_y) / self.cell_h)
        return row, col

    def to_pixels(self, row: int, col: int) -> tuple[int, int]:
        """(row, col) → מרכז המשבצת בפיקסלים."""
        x = int(self.offset_x + col * self.cell_w + self.cell_w / 2)
        y = int(self.offset_y + row * self.cell_h + self.cell_h / 2)
        return x, y
