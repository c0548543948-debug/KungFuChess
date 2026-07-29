"""
דיאלוג ה-Room — משחזר את החלון שמופיע בתמונה בשקופית 6:

    +-------------------------------------+
    | Room                            [X] |
    |                                     |
    |  room name                          |
    |  [_______________________________]  |
    |                                     |
    |   [ Create ]  [ Join ]  [ Cancel ]  |
    +-------------------------------------+

משתמש ב-tkinter שנמצא בספרייה הסטנדרטית, ולכן אין תלות חדשה.

חשוב: לא מספיק לבדוק שה-import מצליח. יש התקנות Windows שבהן
"import tkinter" עובד אבל tk.Tk() נכשל ב-TclError, כי קבצי הריצה של
Tcl/Tk (init.tcl) חסרים. לכן הזמינות נבדקת בניסיון אמיתי ליצור חלון,
וכל דיאלוג עטוף כך שכל תקלה מפילה אותנו לתפריט בשל — ולא מפילה את המשחק.
"""

_tk_probe_done = False
_tk_usable = False


def tk_available() -> bool:
    """
    בודק פעם אחת אם אפשר באמת לפתוח חלון tkinter.
    מנסה ליצור חלון ומיד סוגר אותו — זו הדרך היחידה לגלות שקבצי Tcl
    חסרים, כי הכשל מתרחש ביצירת החלון ולא בייבוא.
    """
    global _tk_probe_done, _tk_usable
    if _tk_probe_done:
        return _tk_usable

    _tk_probe_done = True
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        _tk_usable = True
    except Exception:
        _tk_usable = False

    return _tk_usable


def show_room_dialog() -> tuple[str, str | None]:
    """
    פותח את חלון ה-Room ומחזיר (action, room_id):
        ("create", None)   — ליצור חדר חדש
        ("join", "17")     — להצטרף לחדר לפי המזהה שהוקלד
        ("cancel", None)   — ביטול, סגירת החלון או Esc
    """
    if tk_available():
        try:
            return _tk_room_dialog()
        except Exception as exc:            # תקלת GUI לא תפיל את המשחק
            print(f"[CLIENT] חלון ה-Room נכשל ({exc}) — עוברים לתפריט טקסט.")

    from client.ui.shell_login import show_room_menu
    return show_room_menu()


def _tk_room_dialog() -> tuple[str, str | None]:
    """המימוש הגרפי בפועל. מופרד כדי שאפשר יהיה לעטוף אותו."""
    import tkinter as tk
    from tkinter import messagebox

    result: dict = {"action": "cancel", "room_id": None}

    root = tk.Tk()
    root.title("Room")
    root.resizable(False, False)

    frame = tk.Frame(root, padx=16, pady=14)
    frame.pack()

    tk.Label(frame, text="room name", anchor="w").grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))

    entry = tk.Entry(frame, width=38)
    entry.grid(row=1, column=0, columnspan=3, sticky="we", ipady=4, pady=(0, 14))
    entry.focus_set()

    def close_with(action: str) -> None:
        room_id = entry.get().strip()

        # Join בלי מזהה הוא חסר משמעות — מיידעים ולא סוגרים
        if action == "join" and not room_id:
            messagebox.showwarning("Room", "יש להזין מזהה חדר כדי להצטרף.",
                                   parent=root)
            return

        result["action"] = action
        result["room_id"] = room_id or None
        root.destroy()

    buttons = [
        ("Create", lambda: close_with("create")),
        ("Join",   lambda: close_with("join")),
        ("Cancel", lambda: close_with("cancel")),
    ]
    for col, (label, command) in enumerate(buttons):
        tk.Button(frame, text=label, width=10, command=command).grid(
            row=2, column=col, padx=4)

    # Enter מצטרף לחדר שהוקלד, Esc מבטל — התנהגות מקובלת בדיאלוג
    root.bind("<Return>", lambda _e: close_with("join"))
    root.bind("<Escape>", lambda _e: close_with("cancel"))
    root.protocol("WM_DELETE_WINDOW", lambda: close_with("cancel"))

    _center(root)
    root.mainloop()

    return result["action"], result["room_id"]


def show_room_created(room_id: str) -> None:
    """
    מציג את מזהה החדר שנוצר.
    שקופית 6: "Create: Generated a new room id, and writes it on top of
    the screen" — המזהה מוצג גם כאן וגם ב-HUD מעל הלוח.
    """
    if tk_available():
        try:
            _tk_message("Room created",
                        f"מזהה החדר שלך:\n\n{room_id}\n\n"
                        f"מסרי אותו לשחקן השני כדי שיצטרף.")
            return
        except Exception:
            pass

    # גרסת הטקסט — בולטת, כדי שלא תיבלע בין שאר הפלט
    print("\n" + "=" * 46)
    print(f"   מזהה החדר שלך:  {room_id}")
    print("   מסרי אותו לשחקן השני כדי שיצטרף.")
    print("=" * 46 + "\n")


def show_room_error(message: str) -> None:
    """מציג שגיאה שהוחזרה מהשרת (חדר לא קיים וכדומה)."""
    if tk_available():
        try:
            _tk_message("Room", message, error=True)
            return
        except Exception:
            pass

    print(f"\n  שגיאה: {message}\n")


def _tk_message(title: str, message: str, error: bool = False) -> None:
    """חלון הודעה פשוט."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        if error:
            messagebox.showerror(title, message, parent=root)
        else:
            messagebox.showinfo(title, message, parent=root)
    finally:
        root.destroy()


def _center(window) -> None:
    """ממרכז את החלון על המסך."""
    window.update_idletasks()
    width, height = window.winfo_width(), window.winfo_height()
    x = (window.winfo_screenwidth() - width) // 2
    y = (window.winfo_screenheight() - height) // 3
    window.geometry(f"+{x}+{y}")
