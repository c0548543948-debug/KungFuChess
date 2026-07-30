"""
הגדרות השרת.

עד היום זה היה קובץ קבועים. הבעיה עם קבועים בקוד היא שסודות אינם
יכולים לשבת בהם: סוד שנמצא ב-git אינו סוד, וכל מי שרואה את המאגר
יכול לזייף טוקן לכל משתמש. לכן ההגדרות עברו ל-pydantic-settings.

מאיפה מגיעים הערכים, לפי סדר עדיפות יורד:
    1. משתני סביבה — כך זה עובד ב-Kubernetes, שם סודות מגיעים מ-Secret
    2. קובץ .env מקומי — לפיתוח. אינו נכנס לגיט; ראה .env.example
    3. ברירות המחדל שכאן

כל השמות נושאים את הקידומת KFC_, כלומר השדה token_secret נקרא
KFC_TOKEN_SECRET בסביבה. הקידומת מונעת התנגשות עם משתנים של המערכת.

למה pydantic-settings ולא קריאה ישירה ל-os.environ: הערכים מאומתים
בעליית השרת. משתנה סביבה הוא תמיד מחרוזת, וקלט כמו KFC_TOKEN_TTL_SEC=abc
או סוד באורך ארבעה תווים יעצור את השרת עם הודעה מפורשת, במקום להיכשל
מאוחר יותר במקום שאין לו קשר לסיבה.
"""
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="KFC_",
        extra="ignore",          # משתני סביבה זרים אינם מפילים את השרת
    )

    # --- מסד נתונים ---
    db_path: str = "server/db/chess.db"

    # --- טוקן סשן ---
    # None פירושו שהשרת יגריל סוד לכל הרצה ויתריע. זה נוח לפיתוח,
    # ופסול לייצור: טוקנים ייפסלו בכל אתחול, ובכמה עותקים של השרת
    # כל עותק יחתום בסוד אחר. אין ברירת מחדל קבועה בכוונה.
    token_secret: str | None = Field(default=None, min_length=16)
    token_ttl_sec: int = Field(default=12 * 60 * 60, gt=0)

    # --- ELO והתאמה ---
    starting_rating: int = Field(default=1200, gt=0)
    elo_range: int = Field(default=100, gt=0)
    matchmaking_timeout_sec: int = Field(default=60, gt=0)

    # --- התנתקות ---
    # כמה זמן ממתינים לשחקן שהתנתק לפני פרישה אוטומטית. החלון הזה הוא
    # מה שהופך את resume לשימושי — ראה handle_resume.
    disconnect_resign_sec: int = Field(default=20, gt=0)

    # --- ולידציה של פרטי הרשמה ---
    min_username_len: int = Field(default=3, gt=0)
    max_username_len: int = Field(default=20, gt=0)
    min_password_len: int = Field(default=4, gt=0)

    @field_validator("token_secret", mode="before")
    @classmethod
    def _blank_secret_is_unset(cls, value):
        """
        KFC_TOKEN_SECRET= ריק נחשב "לא הוגדר" ולא "מחרוזת באורך אפס".

        בלי זה, מי שמעתיק את .env.example ולא ממלא את הסוד מקבל
        ValidationError על אורך מינימלי — במקום האזהרה הידידותית
        שנועדה בדיוק למצב הזה. זו חוויית ההתקנה הראשונה, וכדאי
        שהיא תעבוד.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value


settings = Settings()


# ------------------------------------------------------------------ #
#  שמות ברמת המודול                                                    #
# ------------------------------------------------------------------ #
# שישה קבצים כבר מייבאים "from server.config import X". השמות נשמרים
# כדי שהמעבר לא ידרוש לגעת בהם, ומצביעים על אותו אובייקט settings.
# קוד חדש יכול לייבא את settings ישירות.

DB_PATH = settings.db_path
TOKEN_TTL_SEC = settings.token_ttl_sec
STARTING_RATING = settings.starting_rating
ELO_RANGE = settings.elo_range
MATCHMAKING_TIMEOUT_SEC = settings.matchmaking_timeout_sec
DISCONNECT_RESIGN_SEC = settings.disconnect_resign_sec
MIN_USERNAME_LEN = settings.min_username_len
MAX_USERNAME_LEN = settings.max_username_len
MIN_PASSWORD_LEN = settings.min_password_len

# HOST ו-PORT הוסרו: uvicorn מקבל אותם משורת הפקודה או מ-docker-compose,
# ואיש לא ייבא אותם מכאן מעולם.
