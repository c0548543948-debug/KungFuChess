"""
שכבת תאימות בלבד — הוחלפה ב-GameManager.

החדרים מעולם לא נשמרו כאן במסד נתונים אלא ב-dict בזיכרון, ולכן המקום
הטבעי שלהם אינו תיקיית db. הם עברו ל-server/services/game_manager.py.

לקוד חדש: השתמשי ישירות ב-
    from server.services.game_manager import manager
"""
from server.services.game_manager import manager


def create_room(room_id: str, username: str):
    """
    נשמר לתאימות. שימי לב: ל-GameManager יש הקצאת מזהים משלו, ולכן
    room_id שמועבר כאן מתעלמים ממנו והחדר מקבל מזהה חדש.
    """
    return manager.create_room(username)


def get_room(room_id: str):
    return manager.get_room(room_id)


def join_room(room_id: str, username: str):
    return manager.join_room(room_id, username)


def delete_room(room_id: str):
    manager.remove_room(room_id)
