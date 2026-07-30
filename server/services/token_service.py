"""
הנפקה ואימות של טוקן סשן חתום.

מה זה פותר. עד היום, אם חיבור ה-WebSocket נפל באמצע משחק — הלקוח חזר
למסך שם משתמש וסיסמה, והמשחק אבד. הטוקן הוא פתקה חתומה שהשרת נותן
בכניסה ("זה alice, בתוקף עד ..."), והלקוח מציג אותה בהתחברות מחדש
במקום להזין סיסמה שנית.

מה זה לא פותר. הטוקן אינו מוסיף אבטחה לחיבור פתוח. השרת שומר את שם
המשתמש כמשתנה מקומי של החיבור ומעביר אותו לכל handler, ולכן ממילא
אי אפשר להתחזות בתוך חיבור קיים.

למה זה בכל זאת חשוב לעתיד: בארכיטקטורה המבוזרת ה-Gateway הוא תהליך
נפרד וחסר מצב, שצריך לדעת מי השולח בלי לפנות למסד הנתונים. אימות
חתימה הוא חישוב מקומי של מיקרו-שניות, ולכן זה בדיוק הכלי הנכון שם.

הפורמט:
    <username_b64>.<expiry_unix>.<hmac_sha256>
שני החלקים הראשונים גלויים לקריאה — זו אינה הצפנה. מה שהחתימה מבטיחה
הוא שאי אפשר לשנות אותם: כל שינוי בשם או בתאריך התפוגה שובר אותה,
ורק מי שמחזיק בסוד יכול לייצר חתימה תקפה חדשה.
"""
import base64
import binascii
import hashlib
import hmac
import secrets
import time

from server.config import TOKEN_TTL_SEC, settings

SECRET_ENV_VAR = "KFC_TOKEN_SECRET"

if settings.token_secret:
    _SECRET = settings.token_secret.encode("utf-8")
    IS_EPHEMERAL_SECRET = False
else:
    # אין סוד מקודד בקוד. סוד קבוע שיושב ב-git הוא לא סוד, ומספיק
    # שמישהו יראה את המאגר כדי שיוכל לזייף טוקן לכל משתמש.
    # בהיעדר הגדרה מגרילים סוד חדש בכל הרצה; המחיר הוא שטוקנים
    # פגים באתחול השרת, וזו התנהגות סבירה לפיתוח.
    _SECRET = secrets.token_bytes(32)
    IS_EPHEMERAL_SECRET = True


def startup_warning() -> str | None:
    """הודעה להדפסה בעליית השרת, או None אם הסוד מוגדר כראוי."""
    if not IS_EPHEMERAL_SECRET:
        return None
    return (f"[AUTH] {SECRET_ENV_VAR} לא הוגדר — נוצר סוד זמני. "
            f"טוקנים קיימים יפוגו באתחול הבא של השרת. "
            f"ראה .env.example")


def issue(username: str, now: float | None = None) -> str:
    """מנפיק טוקן חתום למשתמש, בתוקף ל-TOKEN_TTL_SEC שניות."""
    now = time.time() if now is None else now
    expiry = int(now) + TOKEN_TTL_SEC
    payload = f"{_encode(username)}.{expiry}"
    return f"{payload}.{_sign(payload)}"


def verify(token: str, now: float | None = None) -> str | None:
    """
    מחזיר את שם המשתמש אם הטוקן תקף, אחרת None.

    סדר הבדיקות מכוון: קודם החתימה ורק אחריה התפוגה. טוקן מזויף ייפסל
    בלי שנסתמך בכלל על התאריך שכתוב בו.
    """
    if not token:
        return None

    parts = token.split(".")
    if len(parts) != 3:
        return None

    username_b64, expiry_str, signature = parts
    payload = f"{username_b64}.{expiry_str}"

    if not hmac.compare_digest(_sign(payload), signature):
        return None

    try:
        if int(expiry_str) < (time.time() if now is None else now):
            return None
        return _decode(username_b64)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None


def _sign(payload: str) -> str:
    return hmac.new(_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _encode(text: str) -> str:
    """base64 ללא ריפוד, כדי ששם המשתמש לא יכיל נקודה ולא יבלבל את הפיצול."""
    raw = base64.urlsafe_b64encode(text.encode("utf-8"))
    return raw.decode("ascii").rstrip("=")


def _decode(encoded: str) -> str:
    padded = encoded + "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
