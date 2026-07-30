import sqlite3
from server.db.database import get_connection
from server.db.password import hash_password, verify_password, needs_upgrade
from server.config import STARTING_RATING


def register_user(username: str, password: str) -> bool:
    """
    רושם משתמש חדש.
    מחזיר True אם הצליח, False אם השם כבר תפוס.

    הסיסמה נשמרת מגובבת בלבד. הערך שנכנס לעמודה password הוא מחרוזת
    בפורמט scrypt$n$r$p$salt$hash באורך כ-130 תווים — העמודה היא TEXT
    ולכן אין צורך בשינוי סכמה.
    """
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO users (username, password, rating) VALUES (?, ?, ?)",
                (username, hash_password(password), STARTING_RATING)
            )
            conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def authenticate_user(username: str, password: str) -> bool:
    """
    מאמת שם משתמש וסיסמה.
    מחזיר True אם נכון, False אחרת.

    ההשוואה נעשית ב-verify_password ולא ב-==, כדי שזמן התגובה לא יסגיר
    כמה תווים תאמו. שים לב שהפעולה אורכת כ-50ms במכוון: זו העלות שהופכת
    ניחוש המוני מול מסד גנוב ללא כדאי.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT password FROM users WHERE username = ?",
            (username,)
        ).fetchone()
    if row is None:
        return False

    stored = row[0]
    if not verify_password(password, stored):
        return False

    # גיבוב מחדש בכניסה מוצלחת. רלוונטי לשני מקרים: סיסמה ישנה בטקסט גלוי,
    # וגיבוב שנוצר בפרמטרי עבודה שהוחלפו מאז. הכתיבה מתבצעת רק אחרי שהאימות
    # הצליח, ולכן היא לעולם לא נוגעת בשורה של מי שלא ידע את הסיסמה.
    if needs_upgrade(stored):
        _rehash(username, password)

    return True


def _rehash(username: str, password: str) -> None:
    """מחליף את הערך השמור בגיבוב בפרמטרים הנוכחיים."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password = ? WHERE username = ?",
            (hash_password(password), username)
        )
        conn.commit()


def user_exists(username: str) -> bool:
    """
    האם השם רשום. נועד להבחין בין "משתמש לא קיים" ל"סיסמה שגויה"
    בלי לשלם את 50 המילישניות של גיבוב על שם שאינו קיים בכלל.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE username = ?",
            (username,)
        ).fetchone()
    return row is not None


def get_rating(username: str) -> int:
    """מחזיר את הדירוג של המשתמש."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT rating FROM users WHERE username = ?",
            (username,)
        ).fetchone()
    return row[0] if row else STARTING_RATING


def update_rating(username: str, new_rating: int) -> None:
    """מעדכן את הדירוג של המשתמש."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET rating = ? WHERE username = ?",
            (new_rating, username)
        )
        conn.commit()