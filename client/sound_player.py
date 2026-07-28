"""
נגן הקול של המשחק.

מנגן קבצי WAV קצרים דרך pygame.mixer. שני עקרונות מנחים:

1. הנגינה לא חוסמת. לולאת הציור רצה כל 16 מילישניות, וכל המתנה
   לסיום צליל הייתה מגמגמת את התמונה. pygame.Sound.play מחזיר מיד.

2. היעדר קול לעולם לא מפיל את המשחק. אם pygame לא מותקן, אם אין
   התקן שמע, או אם קובץ חסר — המשחק פשוט ירוץ בשקט.
"""
import os
import pathlib

# חייב להיות לפני הייבוא של pygame, אחרת הוא מדפיס באנר לטרמינל
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:
    import pygame
    PYGAME_IMPORTED = True
except ImportError:
    PYGAME_IMPORTED = False


# ברירת המחדל יחסית לתיקיית השורש של הפרויקט, כמו rendering/assets
SOUNDS_DIR = pathlib.Path("client/assets/sounds")

# שם לוגי -> (שם הקובץ, עוצמה 0.0-1.0)
# צליל המהלך שקט יותר בכוונה: במשחק בזמן אמת שני הצדדים זזים במקביל,
# והוא יישמע הכי הרבה פעמים.
SOUND_FILES = {
    "move":      ("move.wav",      0.35),
    "capture":   ("capture.wav",   0.70),
    "promotion": ("promotion.wav", 0.80),
    "illegal":   ("illegal.wav",   0.50),
    "game_over": ("game_over.wav", 0.90),
}


class SoundPlayer:
    def __init__(self, enabled: bool = True, sounds_dir=None):
        self.enabled = enabled
        self._sounds: dict = {}
        self._available = False
        self._dir = pathlib.Path(sounds_dir) if sounds_dir else SOUNDS_DIR

        self._init_mixer()
        if self._available:
            self._load_all()

    def _init_mixer(self) -> None:
        if not PYGAME_IMPORTED:
            print("[SOUND] pygame לא מותקן - המשחק ירוץ ללא קול.")
            return
        try:
            # רק המיקסר, לא pygame המלא: קל יותר ולא פותח חלון שיתנגש ב-OpenCV
            pygame.mixer.init()
            self._available = True
        except Exception as exc:
            print(f"[SOUND] אין התקן שמע ({exc}) - המשחק ירוץ ללא קול.")

    def _load_all(self) -> None:
        """טוען את כל הצלילים לזיכרון פעם אחת, כמו SpriteManager."""
        for name, (filename, volume) in SOUND_FILES.items():
            path = self._dir / filename
            if not path.exists():
                print(f"[SOUND] קובץ חסר: {path}")
                continue
            try:
                sound = pygame.mixer.Sound(str(path))
                sound.set_volume(volume)
                self._sounds[name] = sound
            except Exception as exc:
                print(f"[SOUND] טעינת {path} נכשלה: {exc}")

    def play(self, name: str) -> None:
        """מנגן צליל לפי שמו הלוגי. לא חוסם, ולא נכשל אם הצליל חסר."""
        if not self.enabled or not self._available:
            return
        sound = self._sounds.get(name)
        if sound is None:
            return
        try:
            sound.play()
        except Exception:
            pass

    def toggle_mute(self) -> bool:
        """מחליף בין מושתק לפעיל. מחזיר את המצב החדש."""
        self.enabled = not self.enabled
        return self.enabled

    @property
    def is_available(self) -> bool:
        return self._available

    def loaded_names(self) -> list:
        return sorted(self._sounds)


if __name__ == "__main__":
    import time
    player = SoundPlayer()
    print(f"\nמיקסר זמין: {player.is_available}")
    print(f"צלילים שנטענו: {player.loaded_names()}\n")
    for sound_name in SOUND_FILES:
        status = "OK" if sound_name in player.loaded_names() else "חסר"
        print(f"  מנגן {sound_name:<12} [{status}]")
        player.play(sound_name)
        time.sleep(1.2)
    print("\nסיום הבדיקה.")