# תמונת הדוקר של *השרת* בלבד.
#
# הלקוח אינו רץ כאן במכוון: הוא פותח חלון OpenCV, דיאלוג tkinter ומנגן
# קול דרך כרטיס הקול. שלושת אלה דורשים גישה למסך ולהתקן שמע של המארח,
# מה שהופך הרצה בקונטיינר למסובכת ולא שווה את המאמץ. הריצי את הלקוח
# מקומית והתחברי לשרת שבקונטיינר.

FROM python:3.11-slim

# --- הגדרות פייתון בקונטיינר ---
# PYTHONUNBUFFERED: הלוגים יופיעו מיד ולא ייתקעו במאגר
# PYTHONDONTWRITEBYTECODE: אין טעם בקבצי .pyc בתמונה חד-פעמית
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# חשוב: כמה נתיבים בקוד יחסיים ל-CWD, למשל
#   server/assets/initial_board.csv  ו-  server/db/chess.db
# ולכן שורש העבודה חייב להיות תיקיית הפרויקט.
WORKDIR /app

# מתקינים את התלויות לפני העתקת הקוד, כדי ש-Docker יוכל לשמור את שכבת
# ההתקנה במטמון ולא להתקין מחדש בכל שינוי קוד.
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

# העתקת הקוד. מה שלא נחוץ מסונן ב-.dockerignore
COPY . .

# תיקיות שנוצרות בזמן ריצה
RUN mkdir -p server/db server/logs

EXPOSE 8000

# בדיקת חיות מול ה-endpoint שבנינו ב-server/api/http_router.py
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

# --host 0.0.0.0 הכרחי: ברירת המחדל של uvicorn מאזינה ל-127.0.0.1 בלבד,
# ואז הקונטיינר לא יהיה נגיש מבחוץ גם אם הפורט ממופה.
CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
