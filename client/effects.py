"""
Effects — התיבה "Visual & sound" מהתרשים.

מרכז שלושה דברים שהיו פזורים או חסרים:
  jump bounce — הפרבולה שהייתה מוטמעת בתוך renderer.py
  toast       — הודעות זמניות על המסך; לא היו קיימות כלל, ולכן דחיית
                מהלך מהשרת נזרקה בשקט והמשתמש לא ידע למה כלום לא קרה
  sounds      — מסומן (opt.) בתרשים, ולכן וו בלבד ללא תלות חיצונית
"""
import time


class Effects:
    # גובה מרבי של קשת הקפיצה, ביחידות של שורות לוח
    JUMP_MAX_HEIGHT_ROWS = 0.9

    # כמה זמן הודעה נשארת על המסך
    TOAST_DURATION_MS = 2000

    def __init__(self, sound_enabled: bool = False):
        self._toasts: list[dict] = []
        self._sound_enabled = sound_enabled

    # ------------------------------------------------------------------ #
    #  קשת הקפיצה                                                          #
    # ------------------------------------------------------------------ #

    def jump_row_offset(self, fraction: float) -> float:
        """
        היסט אנכי לכלי קופץ, לפי כמה מהקפיצה כבר עבר (0.0 עד 1.0).

        הנוסחה 4t(1-t) נותנת פרבולה 0 -> 1 -> 0: הכלי עולה לשיא באמצע
        ונוחת בסוף. הסימן שלילי כי row קטן יותר הוא גבוה יותר על המסך.
        """
        fraction = min(1.0, max(0.0, fraction))
        parabola = 4.0 * fraction * (1.0 - fraction)
        return -parabola * self.JUMP_MAX_HEIGHT_ROWS

    # ------------------------------------------------------------------ #
    #  הודעות זמניות                                                       #
    # ------------------------------------------------------------------ #

    def toast(self, message: str, duration_ms: int | None = None) -> None:
        """מוסיף הודעה זמנית. הודעה זהה שכבר מוצגת רק מתחדשת."""
        if not message:
            return

        now = int(time.time() * 1000)
        expires = now + (duration_ms or self.TOAST_DURATION_MS)

        for existing in self._toasts:
            if existing["message"] == message:
                existing["expires_at"] = expires
                return

        self._toasts.append({"message": message, "expires_at": expires})

    def active_toasts(self, now_ms: int) -> list[str]:
        """ההודעות שעדיין בתוקף. מנקה את מה שפג תוך כדי."""
        self._toasts = [t for t in self._toasts if t["expires_at"] > now_ms]
        return [t["message"] for t in self._toasts]

    def clear_toasts(self) -> None:
        self._toasts.clear()

    # ------------------------------------------------------------------ #
    #  סאונד                                                               #
    # ------------------------------------------------------------------ #

    def play(self, name: str) -> None:
        """
        וו לסאונד. מסומן (opt.) בתרשים, ולכן ברירת המחדל היא לא לעשות כלום
        ולא לגרור תלות חיצונית. כדי להפעיל: להעביר sound_enabled=True
        ולממש כאן נגינה בפועל.
        """
        if not self._sound_enabled:
            return
        # מקום למימוש עתידי (winsound / playsound / simpleaudio)
