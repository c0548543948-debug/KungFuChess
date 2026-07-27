"""
GameManager — התיבה "Manage game rooms" מהתרשים.

מחליף את המשתנים הגלובליים ברמת המודול שהיו פזורים בין
server/db/room_repository.py (_rooms) לבין server/services/room_service.py
(_next_room_id). מצב שיושב במשתני מודול הוא גם מה שהתרשים לא מתאר, וגם
מה שחוסם פיצול לכמה תהליכי שרת בהמשך — שרת שני פשוט לא רואה אותם.

כאן מחזור החיים של חדר ושל המשחק שבתוכו מנוהל במקום אחד: יצירת חדר יוצרת
גם את מנוע המשחק, והסרת חדר מפנה גם אותו. קודם לכן שתי הפעולות היו מפוזרות
בין ה-handler לבין ה-service, ולכן היה קל לשכוח אחת מהן.
"""
from server.services import game_service


class GameManager:
    def __init__(self):
        # room_id → {"room_id", "white", "black", "viewers"}
        self._rooms: dict[str, dict] = {}
        self._next_room_id: int = 1

    # --- מחזור חיים ---------------------------------------------------- #

    def _allocate_room_id(self) -> str:
        room_id = str(self._next_room_id)
        self._next_room_id += 1
        return room_id

    def create_room(self, username: str) -> dict:
        """יוצר חדר חדש. הראשון שנכנס הוא הלבן (שקופית 3)."""
        room_id = self._allocate_room_id()
        self._rooms[room_id] = {
            "room_id": room_id,
            "white": username,
            "black": None,
            "viewers": [],
        }
        game_service.create_game(room_id)
        return self._rooms[room_id]

    def create_match_room(self, white: str, black: str) -> dict:
        """יוצר חדר לזוג שמצא המאצ'מייקינג."""
        room = self.create_room(white)
        self.join_room(room["room_id"], black)
        return room

    def join_room(self, room_id: str, username: str) -> dict | None:
        """
        מצרף שחקן לחדר קיים.
        השני שנכנס הוא השחור; כל מי שאחריו הוא צופה (שקופית 6).
        מחזיר None אם החדר לא קיים.
        """
        room = self._rooms.get(room_id)
        if room is None:
            return None

        if username == room["white"] or username == room["black"]:
            return room                      # כבר בפנים, לא מוסיפים שוב
        if room["black"] is None:
            room["black"] = username
        elif username not in room["viewers"]:
            room["viewers"].append(username)
        return room

    def remove_room(self, room_id: str) -> None:
        """סוגר חדר ומפנה גם את מנוע המשחק שלו."""
        game_service.end_game(room_id)
        self._rooms.pop(room_id, None)

    # --- תשאול --------------------------------------------------------- #

    def get_room(self, room_id: str) -> dict | None:
        return self._rooms.get(room_id)

    def players_in(self, room_id: str) -> list[str]:
        """כל מי שנמצא בחדר — שני השחקנים והצופים — בלי ערכי None."""
        room = self._rooms.get(room_id)
        if not room:
            return []
        return [u for u in [room["white"], room["black"], *room["viewers"]] if u]

    def find_room_of(self, username: str) -> str | None:
        """מאתר את החדר שבו נמצא שחקן, או None."""
        for room_id, room in self._rooms.items():
            if username in (room["white"], room["black"]) or username in room["viewers"]:
                return room_id
        return None

    def color_of(self, room_id: str, username: str) -> str | None:
        """
        מחזיר "white" / "black" לשחקן בחדר, ו-None לצופה או לזר.

        זהו מקור האמת היחיד לבעלות על כלים: הצבע נגזר מהזהות שאומתה
        בלוגין ומהשיוך בחדר, ולא ממה שההודעה מהלקוח מצהירה על עצמה.
        """
        room = self._rooms.get(room_id)
        if not room:
            return None
        if username == room["white"]:
            return "white"
        if username == room["black"]:
            return "black"
        return None

    def opponent_of(self, room_id: str, username: str) -> str | None:
        """מחזיר את היריב של שחקן בחדר (לשימוש ב-resign)."""
        room = self._rooms.get(room_id)
        if not room:
            return None
        if username == room["white"]:
            return room["black"]
        if username == room["black"]:
            return room["white"]
        return None

    def room_count(self) -> int:
        return len(self._rooms)

    def game_count(self) -> int:
        return len(game_service._games)


# מופע יחיד לשרת החד-תהליכי. כשיהיה צורך בכמה תהליכים, זו הנקודה שבה
# המצב יעבור לאחסון משותף (Redis וכדומה) במקום לזיכרון המקומי.
manager = GameManager()
