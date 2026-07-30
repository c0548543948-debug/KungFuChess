from pydantic import BaseModel


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    """הרשמה. אותם שדות כמו כניסה, אבל פעולה אחרת לגמרי בשרת."""
    username: str
    password: str


class ResumeRequest(BaseModel):
    """
    חיבור מחדש אחרי נפילת רשת. הלקוח מציג את הטוקן שקיבל בכניסה
    במקום שם וסיסמה, וכך חוזר למשחק שלו בלי לעבור שוב במסך הלוגין.
    """
    token: str


class LoginResponse(BaseModel):
    success: bool
    rating: int | None = None
    # הטוקן מונפק גם בכניסה וגם בהרשמה. הלקוח שומר אותו בזיכרון בלבד
    # ולא על הדיסק — הוא נחוץ רק לאורך הריצה הנוכחית.
    token: str | None = None
    message: str | None = None
