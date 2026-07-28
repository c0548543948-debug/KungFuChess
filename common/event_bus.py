"""
EventBus גנרי — תשתית pub/sub שאינה יודעת דבר על תוכן האירועים.

יושב כאן, מחוץ ל-server ול-client, כי שני הצדדים משתמשים בו:
    השרת  — לניקוד, ללוג מהלכים ולתיעוד חיבורים
    הלקוח — לאפקטים וסאונד

כל צד מחזיק מופע משלו ורשימת אירועים משלו. המחלקה עצמה לא מכירה
אף אחד מהם, ולכן היא לא יוצרת תלות בין הלקוח לשרת.
"""
import traceback
from collections import defaultdict
from typing import Any, Callable


class EventBus:
    def __init__(self):
        self._subscribers: dict[Any, list[Callable]] = defaultdict(list)

    def subscribe(self, event, callback: Callable) -> None:
        """רושם פונקציה שתיקרא בכל פעם שהאירוע מתפרסם."""
        self._subscribers[event].append(callback)

    def unsubscribe(self, event, callback: Callable) -> None:
        if callback in self._subscribers[event]:
            self._subscribers[event].remove(callback)

    def publish(self, event, data: dict | None = None) -> None:
        """
        מפרסם אירוע לכל המנויים עליו.

        שתי הגנות קטנות:
        1. עוברים על עותק של הרשימה, כדי שמנוי שנרשם או מתבטל תוך כדי
           לא ישבור את הלולאה.
        2. מנוי שזורק חריגה לא מפיל את שאר המנויים ולא את המשחק.
           השגיאה כן מודפסת — לא רוצים שתקלה תיעלם בשקט.
        """
        payload = data or {}
        for callback in list(self._subscribers[event]):
            try:
                callback(payload)
            except Exception:
                print(f"[BUS] מנוי לאירוע {event} נכשל:")
                traceback.print_exc()

    def subscriber_count(self, event) -> int:
        return len(self._subscribers[event])