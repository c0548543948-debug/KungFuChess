import csv
import time
from engine.io_utils.board_parser import BoardParser
from engine.model.game_state import GameState
from engine.real_time.real_time_arbiter import RealTimeArbiter
from engine.game_engine import GameEngine
from engine.model.position import Position

BOARD_CSV_PATH = "server/assets/initial_board.csv"

# מילון של כל המשחקים הפעילים: room_id → GameEngine
_games: dict[str, GameEngine] = {}

# שעון לכל משחק: room_id → זמן עדכון אחרון
_last_update: dict[str, float] = {}

# חוב זמן שטרם סומלץ, במילישניות: room_id → שארית
# זהו הלב של תיקון הסחיפה — ראה advance_game.
_accumulator: dict[str, float] = {}

# גודל צעד סימולציה קבוע. צעד קבוע הופך את בדיקת ההתנגשויות בארביטר
# לדטרמיניסטית, בניגוד ל-delta משתנה שתלוי בעומס המכונה.
TICK_MS = 16

# תקרת טיקים להשלמה בסיבוב אחד. בלעדיה, מכונה שנחנקת תיכנס ל-spiral of death:
# ככל שהיא מפגרת יותר כך היא מריצה יותר טיקים, מה שמאט אותה עוד.
MAX_CATCHUP_TICKS = 5

# המרה מאות לאינדקס עמודה
COL_FROM_LETTER = {letter: i for i, letter in enumerate("abcdefgh")}


def _load_initial_board() -> str:
    """קורא את קובץ ה-CSV ומחזיר מחרוזת בפורמט שה-BoardParser מבין."""
    rows = []
    with open(BOARD_CSV_PATH, newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        for row in reader:
            if row:
                rows.append(' '.join(row))
    return '\n'.join(rows)


def create_game(room_id: str) -> None:
    """
    יוצר משחק חדש לחדר.
    נקרא כשמאצ'מייקינג מוצא זוג או כשחדר מתמלא.
    """
    board_str = _load_initial_board()
    board = BoardParser.parse(board_str)
    state = GameState(board)
    arbiter = RealTimeArbiter()
    _games[room_id] = GameEngine(state, arbiter)
    _last_update[room_id] = time.time()
    _accumulator[room_id] = 0.0


def advance_game(room_id: str) -> tuple[list, bool]:
    """
    מקדם את הסימולציה של חדר אחד בצעדים קבועים, לפי הזמן שחלף באמת.

    הגרסה הקודמת חישבה delta_ms = min(int((now - last) * 1000), 16) וקבעה
    _last_update = now. כלומר: אם סיבוב הלולאה ארך 25ms, הסימולציה התקדמה
    16ms בלבד ו-9 המילישניות הנותרות נמחקו לנצח. מכיוון ש-asyncio.sleep(0.016)
    הוא רצפה ולא קצב מדויק, ומעליה נערמים שכפול הלוח, הסריאליזציה ושליחת
    ה-WebSocket — הסיבוב תמיד ארוך מ-16ms, ולכן שעון המשחק רץ לאט משעון הקיר.
    הלקוח, שמבצע אינטרפולציה מול time.time() בקצב מלא, הקדים את השרת,
    הגיע ליעד מוקדם מדי, ואז "קפץ אחורה" כשה-snapshot האמיתי הגיע.

    כאן השארית נשמרת ב-_accumulator במקום להימחק, וטיקים שלמים מורצים כל עוד
    יש חוב. כך זמן הסימולציה מתלכד עם זמן הקיר לאורך זמן.
    """
    engine = _games.get(room_id)
    if engine is None:
        return [], False

    motions_before = len(engine._arbiter._active_motions)

    now = time.time()
    _accumulator[room_id] = _accumulator.get(room_id, 0.0) + (now - _last_update[room_id]) * 1000.0
    _last_update[room_id] = now

    captured_kings: list = []
    ticks = 0
    while _accumulator[room_id] >= TICK_MS and ticks < MAX_CATCHUP_TICKS:
        captured_kings.extend(engine.wait(TICK_MS))
        _accumulator[room_id] -= TICK_MS
        ticks += 1

    # פיגור חריג (המכונה נתקעה, המחשב יצא משינה): מוותרים על יתרת החוב
    # במקום לנסות להשלים אותה ולהיתקע בלולאת השלמה אינסופית.
    if ticks == MAX_CATCHUP_TICKS:
        _accumulator[room_id] = 0.0

    motions_after = len(engine._arbiter._active_motions)

    board_changed = bool(captured_kings) or motions_after < motions_before
    return captured_kings, board_changed


def _parse_pos(pos_str: str) -> Position:
    """
    ממיר מחרוזת כמו 'e2' ל-Position.
    'e' → עמודה 4, '2' → שורה 1 (בקוד שורות מתחילות מ-0)
    """
    col = COL_FROM_LETTER[pos_str[0]]
    row = int(pos_str[1]) - 1
    return Position(row, col)


def handle_move(room_id: str, command: str) -> dict:
    """
    מטפל בפקודת תזוזה.
    command = "e2e5" — מקור + יעד
    """
    engine = _games.get(room_id)
    if engine is None:
        return {"IS_ACCEPTED": False, "REASON": "GAME_NOT_FOUND"}

    source = _parse_pos(command[:2])
    target = _parse_pos(command[2:])
    # הערה: כאן היה קודם איפוס _last_update בקבלת מהלך. עם ה-accumulator
    # האיפוס הזה מזיק — הוא מוחק את הזמן שנצבר מאז הטיק האחרון, בדיוק
    # אותו איבוד זמן שהתיקון בא למנוע. הצבירה מטפלת בזה נכון מעצמה.
    return engine.move_request(source, target)


def handle_jump(room_id: str, command: str) -> dict:
    """
    מטפל בפקודת קפיצה.
    command = "a1" — מיקום בלבד
    """
    engine = _games.get(room_id)
    if engine is None:
        return {"IS_ACCEPTED": False, "REASON": "GAME_NOT_FOUND"}

    pos = _parse_pos(command)
    # כמו ב-handle_move: אין לאפס את _last_update, זה מוחק זמן שנצבר.
    return engine.jump_request(pos)


def get_snapshot(room_id: str):
    """מחזיר snapshot של מצב המשחק."""
    engine = _games.get(room_id)
    if engine is None:
        return None
    return engine.get_snapshot()


def get_active_motions(room_id: str) -> list:
    """מחזיר רשימת כלים בתנועה עם מיקומי אינטרפולציה."""
    engine = _games.get(room_id)
    if engine is None:
        return []
    return engine.get_active_motion_states()


def end_game(room_id: str) -> None:
    """מסיר משחק מהזיכרון בסוף המשחק."""
    _games.pop(room_id, None)
    _last_update.pop(room_id, None)
    _accumulator.pop(room_id, None)

def get_last_motion_metadata(room_id: str, start_time_ms: int) -> dict | None:
    engine = _games.get(room_id)
    if not engine:
        return None
    motions = engine._arbiter._active_motions
    if not motions:
        return None
    motion = motions[-1]
    return {
        "piece_id": motion.piece.id,
        "piece_kind": motion.piece.kind,
        "piece_color": motion.piece.color,
        "start_row": motion.source.row,
        "start_col": motion.source.col,
        "end_row": motion.target.row,
        "end_col": motion.target.col,
        "start_time_ms": start_time_ms,
        "duration_ms": motion.total_duration_ms,
        "is_jump": motion.is_jump
    }