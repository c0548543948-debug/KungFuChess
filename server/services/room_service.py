"""
שכבת תאימות בלבד — הוחלפה ב-GameManager.

ניהול החדרים עבר ל-server/services/game_manager.py, שם המצב יושב בתוך
מופע של מחלקה במקום במשתני מודול. הקובץ הזה נשאר כדי שקוד ישן שמייבא
אותו ימשיך לעבוד, והוא מאציל הכול ל-manager — כך אין שני מקורות אמת.

לקוד חדש: השתמשי ישירות ב-
    from server.services.game_manager import manager
"""
from server.services.game_manager import manager


def create_new_room(username: str) -> dict:
    return manager.create_room(username)


def join_existing_room(room_id: str, username: str) -> dict | None:
    return manager.join_room(room_id, username)


def get_room_by_id(room_id: str) -> dict | None:
    return manager.get_room(room_id)


def close_room(room_id: str) -> None:
    manager.remove_room(room_id)


def create_match_room(white: str, black: str) -> dict:
    return manager.create_match_room(white, black)
