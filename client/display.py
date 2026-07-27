"""
Cv2Display — התיבה "Display shell" מהתרשים.

אחראי על החלון, ה-HUD, הפאנלים ומסך הסיום. הרנדרר נשאר BoardRenderer
טהור שמצייר לוח וכלים בלבד, כפי שכתוב בתיבה שלו: "renders board & pieces".

מה עבר לכאן: טקסט המנצח שהיה מוטמע ב-renderer.py, וה-HUD של מזהה החדר
שהיה פונקציה חופשית ב-main.py.
"""
import cv2


class Cv2Display:
    # צבעים ב-BGRA
    WHITE = (255, 255, 255, 255)
    AMBER = (0, 200, 255, 255)
    GREEN = (0, 255, 0, 255)
    BLACK = (0, 0, 0, 255)

    def __init__(self, window_name: str = "KungFu Chess"):
        self.window_name = window_name
        self._opened = False

    # ------------------------------------------------------------------ #
    #  מחזור חיים של החלון                                                 #
    # ------------------------------------------------------------------ #

    def open(self, mouse_callback=None) -> None:
        cv2.namedWindow(self.window_name)
        if mouse_callback:
            cv2.setMouseCallback(self.window_name, mouse_callback)
        self._opened = True

    def close(self) -> None:
        if self._opened:
            cv2.destroyAllWindows()
            self._opened = False

    def poll_key(self, wait_ms: int = 16) -> int:
        return cv2.waitKey(wait_ms) & 0xFF

    def was_closed_by_user(self) -> bool:
        """True אם המשתמש סגר את החלון ב-X."""
        if not self._opened:
            return False
        try:
            return cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) < 1
        except cv2.error:
            return True

    # ------------------------------------------------------------------ #
    #  ציור השכבה העליונה                                                  #
    # ------------------------------------------------------------------ #

    def show(self, canvas, state, toasts: list[str] | None = None) -> None:
        """מצייר את ה-HUD מעל הלוח ומציג את הפריים."""
        self._draw_room_bar(canvas, state)
        self._draw_toasts(canvas, toasts or [])
        if state.is_game_over:
            self._draw_game_over(canvas, state)
        cv2.imshow(self.window_name, canvas.img)

    def _draw_room_bar(self, canvas, state) -> None:
        """
        מזהה החדר בראש המסך — דרישת שקופית 6 עבור Create ו-Join כאחד.
        """
        if not state.room_id:
            return
        label = f"Room {state.room_id}"
        if state.room_role:
            label += f"  ({state.room_role})"
        canvas.put_text(label, x=12, y=26, font_size=0.7,
                        color=self.WHITE, thickness=2)

    def _draw_toasts(self, canvas, toasts: list[str]) -> None:
        """הודעות זמניות — דחיית מהלך, ניתוק יריב וכדומה."""
        for i, message in enumerate(toasts[:3]):
            canvas.put_text(message, x=12, y=56 + i * 26, font_size=0.65,
                            color=self.AMBER, thickness=2)

    def _draw_game_over(self, canvas, state) -> None:
        """
        פאנל סיום. היה קודם טקסט בודד בתוך renderer.py עם קואורדינטות קשיחות.
        """
        winner = state.winner or "?"
        text = f"WINNER: {str(winner).upper()}"

        height, width = canvas.img.shape[:2]
        band_top, band_bottom = height // 2 - 46, height // 2 + 26

        # רקע כהה למחצה כדי שהטקסט ייקרא מעל הלוח
        region = canvas.img[band_top:band_bottom, :]
        canvas.img[band_top:band_bottom, :] = (region * 0.35).astype(canvas.img.dtype)

        reason = (state.game_over_info or {}).get("reason")
        canvas.put_text(text, x=max(10, width // 2 - 190), y=height // 2,
                        font_size=1.6, color=self.GREEN, thickness=4)
        if reason:
            canvas.put_text(reason, x=max(10, width // 2 - 60), y=height // 2 + 20,
                            font_size=0.6, color=self.WHITE, thickness=1)
