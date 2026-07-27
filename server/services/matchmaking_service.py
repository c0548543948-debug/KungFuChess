"""
שכבת תאימות בלבד — הוחלפה ב-Matchmaker.

התור עבר ל-server/services/matchmaker.py, שם הוא יושב בתוך מופע של מחלקה
במקום במשתנה מודול גלובלי. הקובץ הזה מאציל הכול ל-matchmaker כדי שלא
יתקיימו שני תורים נפרדים במקביל.

לקוד חדש: השתמשי ישירות ב-
    from server.services.matchmaker import matchmaker
"""
from server.services.matchmaker import matchmaker


def add_to_queue(username: str, rating: int) -> None:
    matchmaker.add(username, rating)


def remove_from_queue(username: str) -> None:
    matchmaker.remove(username)


def find_match(username: str, rating: int) -> str | None:
    return matchmaker.find_match(username, rating)


def cleanup_expired() -> None:
    """
    שימי לב: הפונקציה הזו הוגדרה בעבר ומעולם לא נקראה, ולכן ההודעה
    "לא נמצא יריב" שדורשת שקופית 5 לא נשלחה אף פעם.
    כעת game_loop קורא ל-matchmaker.expired() ומודיע לממתינים.
    """
    matchmaker.expired()
