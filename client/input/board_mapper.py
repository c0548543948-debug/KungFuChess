from __future__ import annotations

from engine.model.position import Position
from rendering.config import BoardGeometry


class BoardMapper:
    """
    ממפה קליקים על החלון למשבצות בלוח.

    הגאומטריה מגיעה מ-rendering.config ולא מוגדרת כאן, מפני שהיא
    חייבת להיות זהה לזו שה-renderer מצייר לפיה. קודם לכן שני הקבצים
    החזיקו עותק משלהם, ופער ביניהם היה גורם לקליקים לנחות במשבצת
    שכנה בלי ששום דבר ייראה שבור.
    """

    def __init__(self, geometry: BoardGeometry | None = None):
        # ברירת המחדל מניחה את ממדי תמונת הלוח שבתיקיית assets.
        # ClientApp מחליף אותה בגאומטריה של התמונה שנטענה בפועל,
        # ברגע שה-renderer נוצר.
        self._geometry = geometry or BoardGeometry()

    def use_geometry(self, geometry: BoardGeometry) -> None:
        """מחליף לגאומטריה שנגזרה מתמונת הלוח האמיתית."""
        self._geometry = geometry

    def to_board_position(self, x: int, y: int) -> Position:
        """קואורדינטות פיקסלים מהמסך → Position של הלוח."""
        row, col = self._geometry.to_cell(x, y)
        return Position(row=row, col=col)

    def to_pixel_coordinates(self, position: Position) -> tuple[int, int]:
        """Position → פיקסלים של מרכז המשבצת."""
        return self._geometry.to_pixels(position.row, position.col)
