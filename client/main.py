"""
נקודת הכניסה ללקוח.

הקובץ הזה היה 310 שורות עם 15 משתנים גלובליים, ומילא לבדו את התפקיד
של ארבע תיבות שונות בתרשים. כל מה שהיה כאן פוזר לרכיבים:

    ClientState   -> client/state.py
    ViewModel     -> client/view_model.py
    Cv2Display    -> client/display.py
    Effects       -> client/effects.py
    ClientApp     -> client/app.py

הרצה:
    python -m client.main                                  שרת מקומי
    python -m client.main --server ws://192.168.1.50:8000/ws
"""
import argparse
import os

from client.app import ClientApp

# ברירת המחדל היא המחשב המקומי, בדיוק כפי שהיה עד היום.
# זה מכסה גם את המקרה של שרת בדוקר, כי docker compose ממפה את פורט
# 8000 של הקונטיינר ל-localhost של המארח.
DEFAULT_SERVER_URL = "ws://localhost:8000/ws"

# משתנה סביבה שימושי כשמריצים כמה לקוחות מסקריפט ולא רוצים לחזור
# על הכתובת בכל פקודה.
ENV_VAR = "KUNGFU_SERVER"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="client.main",
        description="לקוח KungFu Chess",
    )
    parser.add_argument(
        "--server",
        default=os.environ.get(ENV_VAR, DEFAULT_SERVER_URL),
        metavar="URL",
        help=f"כתובת ה-WebSocket של השרת (ברירת מחדל: {DEFAULT_SERVER_URL}, "
             f"ניתן גם דרך משתנה הסביבה {ENV_VAR})",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.server != DEFAULT_SERVER_URL:
        print(f"מתחבר לשרת: {args.server}")
    ClientApp(server_url=args.server).run()


if __name__ == "__main__":
    main()
