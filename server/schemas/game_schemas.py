from pydantic import BaseModel


class MoveRequest(BaseModel):
    """בקשת תזוזה מהקליינט — למשל 'e2e5'"""
    command: str


class MoveEvent(BaseModel):
    """אירוע תזוזה שהשרת שולח לכל הקליינטים"""
    piece_id: str
    from_row: int
    from_col: int
    to_row: int
    to_col: int
    start_time_ms: int
    duration_ms: int
    # מסומן במפורש כדי שהלקוח לא יצטרך להסיק את סוג האירוע
    # מנוכחות/היעדר שדות. ראה הערה ב-JumpEvent.
    is_jump: bool = False
    # סוג וצבע הכלי, כדי שהלקוח יוכל לצייר אותו גם כשהוא לא מופיע
    # ב-snapshot. ראה הערה ב-JumpEvent.
    piece_kind: str | None = None
    piece_color: str | None = None


class JumpEvent(BaseModel):
    """אירוע קפיצה שהשרת שולח לכל הקליינטים"""
    piece_id: str
    row: int
    col: int
    start_time_ms: int
    duration_ms: int
    # קריטי: Pydantic זורק כל שדה שלא הוצהר כאן, ולכן בלי השדה הזה
    # ה-is_jump=True שנוצר ב-get_last_motion_metadata לא הגיע ללקוח.
    # הלקוח קרא event.get("is_jump", False), התייחס לקפיצה כאל תזוזה רגילה,
    # וניסה לקרוא event["from_row"] שלא קיים כאן — KeyError שהפיל את החלון.
    is_jump: bool = True
    # בקפיצה, start_jump_motion מסיר את הכלי מהלוח בשרת. ברגע שהשידור הרציף
    # מעדכן את הלקוח, הכלי נעלם גם מה-snapshot שלו — ואז אין מאיפה לשלוף
    # kind/color לבחירת הספרייט. השדות האלה מאפשרים ללקוח לצייר את הכלי
    # באוויר בזמן שהוא לא נמצא על הלוח.
    piece_kind: str | None = None
    piece_color: str | None = None


class GameStateSnapshot(BaseModel):
    """מצב הלוח הסטטי — נשלח כשמשהו משתנה וכל 10 HZ"""
    pieces: list[dict]
    game_over: bool
    winner: str | None = None
    width: int = 8
    height: int = 8
    # ערך הכלים שכל צד אכל, לפי ספירה בשרת. הלקוח לא יכול לגזור זאת
    # מהלוח בגלל הכתרת רגלי — ראה GameState.captured.
    captured: dict = {"white": 0, "black": 0}