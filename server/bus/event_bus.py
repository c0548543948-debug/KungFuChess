"""
ה-bus של השרת.

מחלקת EventBus עצמה עברה ל-common/event_bus.py, כי גם הלקוח משתמש בה
עבור אפקטים וסאונד. כאן נשאר רק המופע של השרת.

הייבוא של EventBus נשמר לתאימות, כדי שקוד שמייבא אותו מכאן ימשיך לעבוד.
"""
from common.event_bus import EventBus

# המופע של השרת. הלקוח מחזיק מופע נפרד משלו — ראה client/bus.py
bus = EventBus()