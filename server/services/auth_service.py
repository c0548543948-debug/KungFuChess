"""
כניסה והרשמה.

השינוי המהותי כאן: עד היום login רשם משתמש חדש כשהאימות נכשל, ולכן
טעות הקלדה בשם המשתמש יצרה חשבון חדש במקום להודיע שהשם אינו קיים.
שתי הפעולות מופרדות עכשיו לחלוטין — login דורש חשבון קיים, register
דורש שהשם יהיה פנוי.

הערה על דליפת מידע: ההפרדה בין "משתמש לא קיים" ל"סיסמה שגויה" מסגירה
אילו שמות רשומים במערכת. שירותים ציבוריים מחזירים לכן הודעה גנרית
אחת. כאן זה ממילא נחשף דרך register, שנכשל על שם תפוס, ולכן נבחרה
הודעה ברורה לטובת המשתמש — זו החלטה מודעת ולא פספוס.
"""
from server.config import MIN_USERNAME_LEN, MAX_USERNAME_LEN, MIN_PASSWORD_LEN
from server.db.user_repository import (register_user, authenticate_user,
                                       user_exists, get_rating)
from server.services import token_service


def login(username: str, password: str) -> dict:
    """כניסה למשתמש קיים. אינה יוצרת חשבון בשום מקרה."""
    error = _validate(username, password)
    if error:
        return _failure(error)

    if not user_exists(username):
        return _failure("משתמש לא קיים. יש להירשם תחילה.")

    if not authenticate_user(username, password):
        return _failure("סיסמה שגויה")

    return _success(username, None)


def register(username: str, password: str) -> dict:
    """יצירת חשבון חדש. נכשלת אם השם תפוס."""
    error = _validate(username, password)
    if error:
        return _failure(error)

    if not register_user(username, password):
        return _failure("שם המשתמש כבר תפוס")

    return _success(username, "נרשמת בהצלחה")


def _validate(username: str, password: str) -> str | None:
    """מחזיר הודעת שגיאה, או None אם הפרטים תקינים."""
    if not username or username != username.strip():
        return "שם המשתמש אינו יכול להיות ריק או להתחיל ברווח"
    if any(character.isspace() for character in username):
        return "שם המשתמש אינו יכול להכיל רווחים"
    if not MIN_USERNAME_LEN <= len(username) <= MAX_USERNAME_LEN:
        return f"שם המשתמש חייב להיות באורך {MIN_USERNAME_LEN}-{MAX_USERNAME_LEN} תווים"
    if len(password) < MIN_PASSWORD_LEN:
        return f"הסיסמה חייבת להיות באורך {MIN_PASSWORD_LEN} תווים לפחות"
    return None


def _success(username: str, message: str | None) -> dict:
    return {
        "success": True,
        "rating": get_rating(username),
        "token": token_service.issue(username),
        "message": message,
    }


def _failure(message: str) -> dict:
    return {"success": False, "rating": None, "token": None, "message": message}
