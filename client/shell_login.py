import time


def login() -> tuple[str, str]:
    """
    מבקש שם משתמש וסיסמה בטרמינל.
    מחזיר (username, password). שם משתמש ריק פירושו ויתור ויציאה.

    השרת רושם משתמש חדש אוטומטית אם השם אינו קיים, ולכן שגיאה כאן
    פירושה כמעט תמיד סיסמה שגויה למשתמש קיים — מצב שכדאי לתת עליו
    ניסיון נוסף במקום לסגור את התוכנית.
    """
    print("=== KungFu Chess ===")
    username = input("Username (ריק = יציאה): ").strip()
    if not username:
        return "", ""
    password = input("Password: ").strip()
    return username, password


def show_menu(username: str, rating: int) -> str:
    """
    מציג את הדירוג ותפריט בחירה.
    מחזיר "play" או "room".
    """
    print(f"\nWelcome, {username}! Rating: {rating}")
    print("\n1. Play (matchmaking)")
    print("2. Room")

    while True:
        choice = input("Choose (1/2): ").strip()
        if choice == "1":
            return "play"
        if choice == "2":
            return "room"
        print("Invalid choice. Please enter 1 or 2.")


def show_room_menu() -> tuple[str, str | None]:
    """
    תפריט החדר — Create / Join / Cancel (שקופית 6).

    מחזיר (action, room_id):
        ("create", None)     — ליצור חדר חדש
        ("join", "17")       — להצטרף לחדר קיים לפי מזהה
        ("cancel", None)     — לחזור לתפריט הראשי

    המצגת מציגה את זה כחלון עם תיבת טקסט, אבל שאר הלקוח עובד בשל
    (וכך גם הלוגין, לפי שקופית 3), ולכן שמרתי על אותו סגנון.
    """
    print("\n--- Room ---")
    print("1. Create  (יוצר חדר חדש ומחזיר מזהה)")
    print("2. Join    (הצטרפות לחדר לפי מזהה)")
    print("3. Cancel")

    while True:
        choice = input("Choose (1/2/3): ").strip()

        if choice == "1":
            return "create", None

        if choice == "2":
            room_id = input("Room ID: ").strip()
            if room_id:
                return "join", room_id
            print("יש להזין מזהה חדר.")
            continue

        if choice == "3":
            return "cancel", None

        print("Invalid choice. Please enter 1, 2 or 3.")