import json
import pathlib
import cv2

# ייבוא מחלקת Img מאותה תיקייה
from rendering.img import Img


class SpriteManager:
    """
    אחראי על:
    1. טעינת כל הספריטים והמטא-דאטה שלהם מהדיסק לזיכרון בעת האתחול
    2. החלטה איזה אנימציה להציג (idle / move / jump / short_rest / long_rest)
    3. חישוב איזה פריים בתוך האנימציה להציג, לפי שעון נפרד לכל כלי
    4. החזרת אובייקט Img של הפריים הנכון

    מה השתנה מהגרסה הקודמת:

    א. config.json לא נקרא כלל. ה-FPS היה מקובע ל-8 לכל המצבים, בעוד הקבצים
       מגדירים ערך שונה לכל state (idle 9, move 10, jump 10, short_rest 4,
       long_rest 3). גם is_loop ו-next_state_when_finished לא היו בשימוש.

    ב. הפריים חושב לפי שעון גלובלי:
           frame_index = (elapsed_ms // frame_duration) % len(frames)
       כאשר elapsed_ms היה זמן יוניקס. התוצאה: כל הכלים על הלוח הציגו את אותו
       פריים בדיוק, ומחזור ההליכה של כלי שיצא לדרך התחיל באמצע במקום מפריים 0.
       כאן יש שעון לכל כלי, שמתאפס בכל מעבר מצב.

    ג. is_loop=false בקפיצה לא כובד — הקפיצה רצה בלולאה במקום להתנגן פעם אחת.

    ד. long_rest נטען לזיכרון ולא הוצג לעולם, כי בחירת המצב הסתפקה ב-short_rest.
       עכשיו next_state_when_finished קובע: אחרי move → long_rest, אחרי jump →
       short_rest, בדיוק כפי שמוגדר ב-assets.
    """

    # ברירות מחדל, לשימוש רק אם config.json חסר או פגום
    DEFAULT_FPS = 8
    DEFAULT_IS_LOOP = True
    DEFAULT_NEXT_STATE = "idle"

    # ממפה מ-kind של הכלי (מהמודל) לאות בשם תיקיית ה-assets
    # למשל: piece.kind == "bishop" → תיקיית "BB" או "BW"
    KIND_TO_LETTER = {
        "bishop": "B",
        "king":   "K",
        "knight": "N",
        "pawn":   "P",
        "queen":  "Q",
        "rook":   "R"
    }

    # ממפה מ-color של הכלי לאות בשם התיקייה
    COLOR_TO_LETTER = {
        "white": "W",
        "black": "B"
    }

    def __init__(self, assets_path: str, piece_size: int = 80):
        """
        assets_path - נתיב לתיקיית assets (שמכילה board.png ו-pieces_classic/)
        piece_size  - גודל הכלי בפיקסלים (ברירת מחדל: 80)
        """
        self._piece_size = piece_size

        # { "BB": { "idle": [Img, ...], "move": [...], ... }, "BW": { ... } }
        self._sprites: dict = {}

        # { "BB": { "idle": {"frame_ms": 111, "is_loop": True, "next": "idle"} } }
        self._meta: dict = {}

        # שעון אנימציה לכל כלי: piece_id → {"state": str, "started_ms": int}
        # זה מה שמאפשר לשני כלים זהים להיות בשלבים שונים של אותה אנימציה.
        self._anim: dict = {}

        # טוען הכל מהדיסק לזיכרון — קורה פעם אחת בלבד בהפעלה
        self._load_all_sprites(assets_path)

    # ------------------------------------------------------------------ #
    #  טעינה                                                               #
    # ------------------------------------------------------------------ #

    def _read_state_config(self, state_folder: pathlib.Path) -> dict:
        """
        קורא את config.json של state מסוים ומחזיר מטא-דאטה מנורמל.
        נופל חזרה לברירות מחדל אם הקובץ חסר, פגום או חלקי.
        """
        fps = self.DEFAULT_FPS
        is_loop = self.DEFAULT_IS_LOOP
        next_state = self.DEFAULT_NEXT_STATE

        try:
            with open(state_folder / "config.json", encoding="utf-8") as f:
                cfg = json.load(f)
            graphics = cfg.get("graphics", {})
            physics = cfg.get("physics", {})

            fps = int(graphics.get("frames_per_sec", fps)) or self.DEFAULT_FPS
            is_loop = bool(graphics.get("is_loop", is_loop))
            next_state = physics.get("next_state_when_finished") or next_state
        except (OSError, ValueError, TypeError):
            pass  # נשארים עם ברירות המחדל

        return {
            "frame_ms": max(1, 1000 // fps),   # כמה זמן כל פריים מוצג
            "is_loop": is_loop,
            "next": next_state,
        }

    def _load_all_sprites(self, assets_path: str) -> None:
        """
        עוברת על כל תיקיית כלי (BB, BW, KB, ...) ועל כל state (idle, move, ...)
        וטוענת את הפריימים ואת המטא-דאטה שלהם לזיכרון.
        """
        pieces_root = pathlib.Path(assets_path) / "pieces_classic"

        for piece_folder in sorted(pieces_root.iterdir()):
            folder_key = piece_folder.name          # "BB", "BW", "KB" וכו'
            self._sprites[folder_key] = {}
            self._meta[folder_key] = {}

            for state_folder in sorted((piece_folder / "states").iterdir()):
                state_name = state_folder.name      # "idle", "move", "jump", ...

                # ממיינים לפי שם הקובץ כדי שהפריימים ייטענו בסדר 1, 2, 3, 4, 5
                sprite_files = sorted((state_folder / "sprites").iterdir(),
                                      key=lambda f: f.name)

                frames = []
                for sprite_file in sprite_files:
                    img = Img().read(
                        str(sprite_file),
                        size=(self._piece_size, self._piece_size),
                        keep_aspect=True,
                        interpolation=cv2.INTER_AREA
                    )
                    frames.append(img)

                self._sprites[folder_key][state_name] = frames
                self._meta[folder_key][state_name] = self._read_state_config(state_folder)

    # ------------------------------------------------------------------ #
    #  עזר פנימי                                                           #
    # ------------------------------------------------------------------ #

    def _get_folder_key(self, piece) -> str:
        """
        ממיר אובייקט Piece לשם תיקיית ה-assets שלו.
        לדוגמה: bishop + black → "BB", king + white → "KW"
        """
        kind_letter = self.KIND_TO_LETTER[piece.kind]
        color_letter = self.COLOR_TO_LETTER[piece.color]
        return kind_letter + color_letter

    def _pick_state_name(self, piece, is_moving: bool, is_jump: bool, folder_key: str) -> str:
        """
        מחליט איזה אנימציה להפעיל:

        is_jump    → "jump"
        is_moving  → "move"
        cooldown>0 → מצב המנוחה שנקבע ב-next_state_when_finished של המצב הקודם:
                     אחרי הליכה → "long_rest", אחרי קפיצה → "short_rest"
        אחרת       → "idle"
        """
        if is_jump:
            return "jump"
        if is_moving:
            return "move"

        if piece.cooldown_remaining > 0:
            previous = self._anim.get(piece.id, {}).get("state")

            # זה עתה סיים תנועה — שואלים את ה-assets לאן ממשיכים
            if previous in ("move", "jump"):
                next_state = self._meta[folder_key][previous]["next"]
                if next_state in self._sprites[folder_key]:
                    return next_state

            # כבר במנוחה — נשארים בה עד שה-cooldown נגמר
            if previous in ("short_rest", "long_rest"):
                return previous

            # נכנס ל-cooldown בלי שראינו את התנועה (למשל אחרי חיבור מחדש)
            return "short_rest" if "short_rest" in self._sprites[folder_key] else "idle"

        return "idle"

    # ------------------------------------------------------------------ #
    #  ממשק ציבורי                                                         #
    # ------------------------------------------------------------------ #

    def get_frame(self, piece, elapsed_ms: int,
                  is_moving: bool = False,
                  is_jump: bool = False) -> Img:
        """
        מחזיר את הפריים הנכון עבור הכלי בנקודת הזמן elapsed_ms.

        piece      - אובייקט Piece (או PieceView בצד הלקוח)
        elapsed_ms - שעון במילישניות. משמש כנקודת ייחוס בלבד: מה שקובע הוא
                     כמה זמן חלף מאז שהכלי הזה נכנס למצב הנוכחי.
        is_moving  - True אם הכלי בתנועה רגילה
        is_jump    - True אם הכלי באמצע קפיצה
        """
        folder_key = self._get_folder_key(piece)
        state_name = self._pick_state_name(piece, is_moving, is_jump, folder_key)

        frames = self._sprites[folder_key][state_name]
        meta = self._meta[folder_key][state_name]

        # שעון פרטי לכלי: מתאפס בכל מעבר מצב, כך שכל אנימציה מתחילה מפריים 0
        record = self._anim.get(piece.id)
        if record is None or record["state"] != state_name:
            record = {"state": state_name, "started_ms": elapsed_ms}
            self._anim[piece.id] = record

        state_elapsed = max(0, elapsed_ms - record["started_ms"])
        frame_index = state_elapsed // meta["frame_ms"]

        if meta["is_loop"]:
            frame_index %= len(frames)
        else:
            # אנימציה חד-פעמית (קפיצה): נעצרת ומחזיקה את הפריים האחרון
            frame_index = min(frame_index, len(frames) - 1)

        return frames[frame_index]

    def forget_piece(self, piece_id: str) -> None:
        """מנקה את שעון האנימציה של כלי שיצא מהמשחק (נאכל)."""
        self._anim.pop(piece_id, None)
