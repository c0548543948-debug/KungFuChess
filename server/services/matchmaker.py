"""
Matchmaker — התיבה "Match players" מהתרשים.

מחליף את המשתנה הגלובלי _waiting שהיה ב-matchmaking_service.
הדרישה עצמה משקופית 5: מוצא יריב עם ELO בטווח ±100 שגם מחפש משחק,
ואם אחרי דקה לא נמצא — הממתין מקבל הודעה שאי אפשר למצוא.
"""
import time

from server.config import ELO_RANGE, MATCHMAKING_TIMEOUT_SEC


class Matchmaker:
    def __init__(self):
        # [{"username": str, "rating": int, "joined_at": float}, ...]
        self._waiting: list[dict] = []

    # --- ניהול התור --------------------------------------------------- #

    def add(self, username: str, rating: int) -> None:
        """מוסיף שחקן לתור ההמתנה (quick match)."""
        self.remove(username)          # למניעת כפילות אם לחץ פעמיים
        self._waiting.append({
            "username": username,
            "rating": rating,
            "joined_at": time.time(),
        })

    def remove(self, username: str) -> None:
        self._waiting = [p for p in self._waiting if p["username"] != username]

    def is_waiting(self, username: str) -> bool:
        return any(p["username"] == username for p in self._waiting)

    # --- התאמה --------------------------------------------------------- #

    def find_match(self, username: str, rating: int) -> str | None:
        """
        מחפש יריב מתאים בתור. מחזיר את שמו אם נמצא, אחרת None.
        מדלג על מועמדים שפג תוקפם ועל השחקן עצמו.
        """
        now = time.time()
        for candidate in self._waiting:
            if candidate["username"] == username:
                continue
            if now - candidate["joined_at"] > MATCHMAKING_TIMEOUT_SEC:
                continue
            if abs(candidate["rating"] - rating) <= ELO_RANGE:
                return candidate["username"]
        return None

    def expired(self) -> list[str]:
        """
        מחזיר את מי שממתין יותר מ-MATCHMAKING_TIMEOUT_SEC ומסיר אותם מהתור.

        קודם לכן הייתה כאן cleanup_expired() שאיש לא קרא לה, ולכן ההודעה
        "לא נמצא יריב" שדורשת שקופית 5 מעולם לא נשלחה. עכשיו game_loop
        קורא לזה ומודיע לממתינים.
        """
        now = time.time()
        timed_out = [p["username"] for p in self._waiting
                     if now - p["joined_at"] > MATCHMAKING_TIMEOUT_SEC]
        for username in timed_out:
            self.remove(username)
        return timed_out

    def waiting_count(self) -> int:
        return len(self._waiting)


matchmaker = Matchmaker()
