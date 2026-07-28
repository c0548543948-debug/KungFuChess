"""
נקודת הכניסה ללקוח.

הקובץ הזה היה 310 שורות עם 15 משתנים גלובליים, ומילא לבדו את התפקיד
של ארבע תיבות שונות בתרשים. כל מה שהיה כאן פוזר לרכיבים:

    ClientState   -> client/state.py
    ViewModel     -> client/view_model.py
    Cv2Display    -> client/display.py
    Effects       -> client/effects.py
    ClientApp     -> client/app.py
"""
from client.app import ClientApp


def main() -> None:
    ClientApp().run()


if __name__ == "__main__":
    main()
