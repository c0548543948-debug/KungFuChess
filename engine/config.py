# config.py
import json
import pathlib

# ---------------------------------------------------------------------------
#  מהירויות תנועה — נגזרות מקבצי ה-assets
# ---------------------------------------------------------------------------
# כל state של כל כלי מגדיר speed_m_per_sec בקובץ config.json שלו.
# יחידת המרחק היא משבצת אחת, ולכן משך צעד = 1000 / speed.
# הערכים זהים בכל 12 תיקיות הכלים: הליכה 1.5, קפיצה 3.0 (קפיצה מהירה פי 2).
#
# מה היה כאן קודם:
#     CELL_SIZE   = 100    # פיקסלים למשבצת
#     PIECE_SPEED = 100    # פיקסלים לשנייה
#     STEP_DURATION_MS = int((CELL_SIZE / PIECE_SPEED) * 1000)   # = 1000
#
# שני הקבועים הוסרו. השנייה-למשבצת מעולם לא נבחרה כהחלטת עיצוב — היא נפלה
# מהחילוק של שני מספרים שבמקרה היו זהים. גרוע מכך, CELL_SIZE=100 היה פשוט
# שגוי: תמונת הלוח היא 822x828 ולכן משבצת היא ~102.5 פיקסלים, והרנדרר ממילא
# חישב זאת בעצמו מממדי התמונה ולא השתמש בקבוע. כלומר קבוע תצוגה מת ושגוי
# היה זה שקבע בחשאי את מהירות המשחק.
#
# הערה על שכבות: המנוע קורא כאן קובץ נתונים מתיקיית ה-assets. זו אמנם תלות
# כלפי מטה, אבל היא בקובץ JSON ולא בקוד תצוגה, והיא מאפשרת מקור אמת יחיד.
# ה-fallback מבטיח שהמנוע ימשיך לעבוד גם בלי תיקיית ה-assets (למשל בטסטים).

_ASSET_STATES = (pathlib.Path(__file__).resolve().parent.parent
                 / "rendering" / "assets" / "pieces_classic" / "PW" / "states")


def _speed_from_assets(state: str, fallback: float) -> float:
    """קורא speed_m_per_sec של state מסוים, עם נפילה חזרה לערך ברירת מחדל."""
    try:
        with open(_ASSET_STATES / state / "config.json", encoding="utf-8") as f:
            speed = float(json.load(f)["physics"]["speed_m_per_sec"])
        return speed if speed > 0 else fallback
    except (OSError, KeyError, ValueError, TypeError):
        return fallback


MOVE_SPEED_SQUARES_PER_SEC = _speed_from_assets("move", 1.5)
JUMP_SPEED_SQUARES_PER_SEC = _speed_from_assets("jump", 3.0)

# משך מעבר משבצת אחת בהליכה רגילה (~666ms)
STEP_DURATION_MS = int(1000 / MOVE_SPEED_SQUARES_PER_SEC)

# משך קפיצה הגנתית במקום (~333ms). הקפיצה מהירה יותר בכוונה —
# היא מהלך התחמקות, לא תנועה.
JUMP_DURATION_MS = int(1000 / JUMP_SPEED_SQUARES_PER_SEC)

COOLDOWN_BY_KIND = {
    "pawn": 1500,        # רגלי זקוק רק ל-1.5 שניות
    "queen": 5000,       # מלכה חזקה זקוקה ל-5 שניות
    "king": 2000,
    "rook": 3000,
    "bishop": 3000,
    "knight": 3000
}

DEFAULT_COOLDOWN = 3000