"""
Cv2Display — התיבה "Display shell" מהתרשים.

אחראי על החלון, ה-HUD, הפאנל הצדדי ומסך הסיום. הרנדרר נשאר BoardRenderer
טהור שמצייר לוח וכלים בלבד, כפי שכתוב בתיבה שלו: "renders board & pieces".

הפאנל הצדדי מצויר על קנבס מורחב מימין ללוח, ולא מעליו, כדי שלא יסתיר
משבצות. מכיוון שהלוח נשאר בפינה (0,0), מיפוי הקליקים ב-BoardMapper
לא מושפע כלל.

כל הטקסט עובר דרך client/text_render כדי שעברית תוצג כעברית ולא
כסימני שאלה — cv2.putText לבדו תומך ב-ASCII בלבד.
"""
import cv2
import numpy as np

from client.ui.text_render import put_text
from rendering.img import Img


class Cv2Display:
    # צבעים ב-BGRA
    WHITE = (255, 255, 255, 255)
    GREY = (170, 170, 170, 255)
    AMBER = (0, 200, 255, 255)
    GREEN = (0, 255, 0, 255)
    PANEL_BG = (38, 34, 30, 255)

    PANEL_WIDTH = 300
    MAX_LOG_ROWS = 14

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
        if not self._opened:
            return False
        try:
            return cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) < 1
        except cv2.error:
            return True

    # ------------------------------------------------------------------ #
    #  הצגה                                                                #
    # ------------------------------------------------------------------ #

    def show(self, canvas, state, toasts: list[str] | None = None) -> None:
        frame = self._compose(canvas)
        self._draw_room_bar(frame, state)
        self._draw_panel(frame, state, canvas.img.shape[1])
        self._draw_toasts(frame, toasts or [])
        if state.is_game_over:
            self._draw_game_over(frame, state, canvas.img.shape[1])
        cv2.imshow(self.window_name, frame.img)

    def _compose(self, canvas) -> Img:
        """בונה קנבס רחב יותר: הלוח משמאל, פאנל ריק מימין."""
        height, width = canvas.img.shape[:2]
        channels = canvas.img.shape[2]

        wide = np.zeros((height, width + self.PANEL_WIDTH, channels), dtype=canvas.img.dtype)
        wide[:, :width] = canvas.img
        wide[:, width:] = self.PANEL_BG[:channels]

        frame = Img()
        frame.img = wide
        return frame

    # ------------------------------------------------------------------ #
    #  שכבות                                                               #
    # ------------------------------------------------------------------ #

    def _draw_room_bar(self, frame, state) -> None:
        """מזהה החדר בראש המסך — דרישת שקופית 6."""
        if not state.room_id:
            return
        label = f"Room {state.room_id}"
        if state.room_role:
            label += f"  ({state.room_role})"
        put_text(frame.img, label, 12, 26, size=19, color=self.WHITE, thickness=2)

    def _draw_panel(self, frame, state, board_width: int) -> None:
        """שמות השחקנים, הניקוד ולוג המהלכים."""
        x = board_width + 16
        y = 40
        material = state.material()

        put_text(frame.img, "PLAYERS", x, y, size=18, color=self.GREY)
        y += 34

        for color in ("white", "black"):
            name = state.white_player if color == "white" else state.black_player
            rating = state.ratings.get(color)
            is_me = state.my_color == color

            marker = ">" if is_me else " "
            head = f"{marker} {color.upper()}"
            if rating is not None:
                head += f"  ({rating})"
            put_text(frame.img, head, x, y,
                     size=18, color=self.AMBER if is_me else self.WHITE)
            y += 24

            # גודל גדול יותר משאר הפאנל: אותיות עבריות נמוכות מלטיניות
            # באותו גודל נומינלי (אין להן זנבות עולים/יורדים), ושם משתמש
            # בעברית ב-17 יוצא זעיר.
            put_text(frame.img, name or "waiting...", x + 16, y,
                     size=21, color=self.WHITE)
            y += 26

            # ניקוד שמתחיל ב-39 ויורד בערך כל כלי שנאכל לצד הזה
            put_text(frame.img, f"score: {material[color]} / {state.FULL_ARMY}",
                     x + 16, y, size=17, color=self.GREEN)
            y += 34

        # הפרש חומרי — מי מוביל כרגע
        diff = material["white"] - material["black"]
        if diff:
            leader = "WHITE" if diff > 0 else "BLACK"
            put_text(frame.img, f"{leader} +{abs(diff)}", x, y,
                     size=18, color=self.GREEN)
        y += 34

        put_text(frame.img, "MOVES", x, y, size=18, color=self.GREY)
        y += 28

        for entry in state.move_log[-self.MAX_LOG_ROWS:]:
            side = (entry.get("color") or "?")[:1].upper()
            tag = "^" if entry.get("kind") == "jump" else " "
            put_text(frame.img,
                     f"{entry['n']:>3}. {side}{tag} {entry['command']}",
                     x, y, size=16, color=self.WHITE)
            y += 21

    def _draw_toasts(self, frame, toasts: list[str]) -> None:
        for i, message in enumerate(toasts[:3]):
            put_text(frame.img, message, 12, 56 + i * 26,
                     size=18, color=self.AMBER, thickness=2)

    def _draw_game_over(self, frame, state, board_width: int) -> None:
        """פאנל סיום, כולל ההנחיה למשחק חדש."""
        winner = state.winner or "?"
        height = frame.img.shape[0]
        band_top, band_bottom = height // 2 - 60, height // 2 + 50

        # מעמעמים את ערוצי הצבע בלבד. עמעום ערוץ האלפא היה הופך את הפס
        # לשקוף למחצה במקום לכהה, ובתמונה שנשמרת לקובץ זה נראה בהיר יותר.
        region = frame.img[band_top:band_bottom, :board_width, :3]
        frame.img[band_top:band_bottom, :board_width, :3] = \
            (region * 0.3).astype(frame.img.dtype)

        put_text(frame.img, f"WINNER: {str(winner).upper()}",
                 max(10, board_width // 2 - 200), height // 2,
                 size=42, color=self.GREEN, thickness=4)

        reason = (state.game_over_info or {}).get("reason")
        if reason:
            put_text(frame.img, reason, max(10, board_width // 2 - 60),
                     height // 2 + 22, size=17, color=self.GREY)

        put_text(frame.img, "N = new game     Esc = quit",
                 max(10, board_width // 2 - 150), height // 2 + 44,
                 size=20, color=self.WHITE, thickness=2)
