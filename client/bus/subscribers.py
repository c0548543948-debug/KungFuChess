"""
מנויי ה-bus של הלקוח — המקבילה של server/bus/subscribers.py.

בשרת המנויים מתעדים ניקוד ולוגים. כאן המנוי היחיד אחראי על הקול:
הוא מתרגם אירוע לוגי לשם צליל, וזהו. הוא לא יודע איך המשחק עובד,
ולא מחליט מתי אירוע קורה — ההחלטה הזו שייכת ל-ClientApp שמפרסם.

הפרדת התפקידים כאן היא הנקודה: אם תרצי בעתיד גם רטט, גם toast וגם
אנימציה על אותו אירוע, מוסיפים מנוי נוסף בלי לגעת בקוד שמפרסם.
"""
from client.bus.events import ClientEvent


class SoundSubscriber:
    """מנגן צליל אחד לכל אירוע."""

    # אירוע -> שם הצליל ב-SoundPlayer
    EVENT_SOUNDS = {
        ClientEvent.MOVE_PLAYED:    "move",
        ClientEvent.PIECE_CAPTURED: "capture",
        ClientEvent.PAWN_PROMOTED:  "promotion",
        ClientEvent.MOVE_REJECTED:  "illegal",
        ClientEvent.GAME_ENDED:     "game_over",
    }

    def __init__(self, player):
        self._player = player

    def handle(self, event: ClientEvent):
        """
        מייצר פונקציית מנוי עבור אירוע מסוים.

        מחזירים פונקציה ולא משתמשים במתודה אחת, כי ה-bus מעביר למנוי
        רק את ה-data — הוא לא אומר לו איזה אירוע התרחש. הסגירה כאן
        "זוכרת" את האירוע.
        """
        sound_name = self.EVENT_SOUNDS[event]

        def _play(_data: dict) -> None:
            self._player.play(sound_name)

        return _play


def register_all(bus, player) -> SoundSubscriber:
    """
    מחבר את כל אירועי הקול ל-bus. נקרא פעם אחת בעליית הלקוח.
    מחזיר את המנוי, כדי שאפשר יהיה לבטל רישום בבדיקות.

    שימי לב לחלוקה: כאן נקבע *מה נשמע לכל אירוע*, ואילו ההחלטה
    *מתי לפרסם אירוע* נמצאת ב-ClientApp. למשל, צופה לא ישמע צליל
    מהלך לא חוקי — וזה ייאכף שם, בכך שהאירוע כלל לא יפורסם.
    """
    subscriber = SoundSubscriber(player)
    for event in SoundSubscriber.EVENT_SOUNDS:
        bus.subscribe(event, subscriber.handle(event))
    return subscriber