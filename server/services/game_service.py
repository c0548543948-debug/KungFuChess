import csv
import logging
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

# גובה הלוח, להמרה בין דרגה בסימון שחמט לאינדקס שורה.
# חייב להיות זהה ל-BOARD_HEIGHT ב-client/view_model.py.
BOARD_HEIGHT = 8

# פענוח קידומת הפקודה WQe2e5 (שקופית 2): צבע + סוג כלי
COLOR_FROM_LETTER = {"W": "white", "B": "black"}
KIND_FROM_LETTER = {"K": "king", "Q": "queen", "R": "rook",
                    "B": "bishop", "N": "knight", "P": "pawn"}

_log = logging.getLogger("game_service")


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
    ממיר סימון שחמט כמו 'e2' ל-Position.

    'e' → עמודה 4.
    '2' → דרגה 2 בשחמט, שהיא שורה 6 במערך.

    שורה 0 במערך היא השורה העליונה ב-initial_board.csv, כלומר הצד השחור,
    ובשחמט זו דרגה 8. לכן ההמרה היא חיסור ולא חיבור. קודם לכן היה כאן
    row = int(...) - 1, מה שהפך את הלוח ביחס לשחמט תקני.

    חייב להישאר הופכי ל-ViewModel.pos_to_str בלקוח.
    """
    col = COL_FROM_LETTER[pos_str[0]]
    row = BOARD_HEIGHT - int(pos_str[1])
    return Position(row, col)


def _split_command(command: str, is_jump: bool) -> tuple[str | None, str | None, str]:
    """
    מפריד פקודה לקידומת (צבע+סוג) ולחלק המיקומים, לפי שקופית 2.

        תזוזה:  "WQe2e5"  ->  ("white", "queen", "e2e5")
        קפיצה:  "WQe2"    ->  ("white", "queen", "e2")

    תומך גם בפורמט הישן בלי קידומת ("e2e5" / "e2"), כדי שלקוח שלא עודכן
    לא יישבר. אין עמימות: תזוזה היא 6 תווים עם קידומת מול 4 בלעדיה,
    וקפיצה 4 מול 2 — וממילא הן מגיעות בסוגי הודעה נפרדים.

    שימי לב שהצבע כאן הוא *הצהרה של הלקוח* ולא מקור סמכות. הוא משמש
    לזיהוי חוסר סנכרון ולתיעוד בלבד; אכיפת בעלות נעשית מהזהות המאומתת.
    """
    expected_with_prefix = 4 if is_jump else 6

    if len(command) == expected_with_prefix:
        color = COLOR_FROM_LETTER.get(command[0].upper())
        kind = KIND_FROM_LETTER.get(command[1].upper())
        return color, kind, command[2:]

    return None, None, command


def _check_desync(engine, source: Position,
                  claimed_color: str | None, claimed_kind: str | None) -> None:
    """
    משווה את מה שהלקוח הצהיר למה שבאמת עומד על הלוח.
    לא דוחה את המהלך — הלוח בשרת הוא הסמכות, והלקוח פשוט מדווח מה הוא
    חשב שהוא רואה. אי-התאמה מעידה על תצוגה מיושנת אצלו, וזה שווה תיעוד.
    """
    if claimed_color is None and claimed_kind is None:
        return
    try:
        piece = engine._state.board.get_piece_at(source)
    except ValueError:
        return
    if piece is None:
        _log.warning("חוסר סנכרון: הלקוח שלח מהלך מ-%s אך המשבצת ריקה", source)
        return
    if (claimed_color and piece.color != claimed_color) or \
       (claimed_kind and piece.kind != claimed_kind):
        _log.warning("חוסר סנכרון ב-%s: הלקוח הצהיר %s %s, על הלוח %s %s",
                     source, claimed_color, claimed_kind, piece.color, piece.kind)


def handle_move(room_id: str, command: str, actor_color: str | None = None) -> dict:
    """
    מטפל בפקודת תזוזה.
    command     = "WQe2e5" (או "e2e5" בפורמט הישן)
    actor_color = הצבע של השחקן ששלח, כפי שנגזר מהזהות המאומתת בשרת.
                  None מדלג על בדיקת בעלות (לשימוש בטסטים ובכלים פנימיים).
    """
    engine = _games.get(room_id)
    if engine is None:
        return {"IS_ACCEPTED": False, "REASON": "GAME_NOT_FOUND"}

    color, kind, positions = _split_command(command, is_jump=False)
    if len(positions) != 4:
        return {"IS_ACCEPTED": False, "REASON": "BAD_COMMAND"}

    source = _parse_pos(positions[:2])
    target = _parse_pos(positions[2:])
    _check_desync(engine, source, color, kind)

    # הערה: כאן היה קודם איפוס _last_update בקבלת מהלך. עם ה-accumulator
    # האיפוס הזה מזיק — הוא מוחק את הזמן שנצבר מאז הטיק האחרון, בדיוק
    # אותו איבוד זמן שהתיקון בא למנוע. הצבירה מטפלת בזה נכון מעצמה.
    return engine.move_request(source, target, actor_color=actor_color)


def handle_jump(room_id: str, command: str, actor_color: str | None = None) -> dict:
    """
    מטפל בפקודת קפיצה.
    command = "WQe2" (או "e2" בפורמט הישן)
    """
    engine = _games.get(room_id)
    if engine is None:
        return {"IS_ACCEPTED": False, "REASON": "GAME_NOT_FOUND"}

    color, kind, positions = _split_command(command, is_jump=True)
    if len(positions) != 2:
        return {"IS_ACCEPTED": False, "REASON": "BAD_COMMAND"}

    pos = _parse_pos(positions)
    _check_desync(engine, pos, color, kind)
    # כמו ב-handle_move: אין לאפס את _last_update, זה מוחק זמן שנצבר.
    return engine.jump_request(pos, actor_color=actor_color)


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