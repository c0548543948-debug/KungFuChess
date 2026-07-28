from pydantic import BaseModel, model_validator
from rendering.interpolator import interpolate_position, interpolate_jump_fraction


class CellView(BaseModel):
    row: int
    col: int


class PieceView(BaseModel):
    id: str
    kind: str
    color: str
    cell: CellView
    cooldown_remaining: int

    @model_validator(mode='before')
    @classmethod
    def reshape(cls, data: dict) -> dict:
        # הdict מהשרת מגיע עם row/col/cooldown ישירות,
        # אבל הrenderer מצפה ל-piece.cell.row ו-piece.cooldown_remaining
        return {
            "id": data["id"],
            "kind": data["kind"],
            "color": data["color"],
            "cell": {"row": data["row"], "col": data["col"]},
            "cooldown_remaining": data["cooldown"]
        }


class BoardView(BaseModel):
    pieces: list[PieceView]
    width: int
    height: int

    def get_all_pieces(self) -> list[PieceView]:
        return self.pieces

    def is_in_bounds(self, pos) -> bool:
        return 0 <= pos.row < self.height and 0 <= pos.col < self.width

    def get_piece_at(self, pos) -> PieceView | None:
        for piece in self.pieces:
            if piece.cell.row == pos.row and piece.cell.col == pos.col:
                return piece
        return None

    def get_piece_by_id(self, piece_id: str) -> PieceView | None:
        for piece in self.pieces:
            if piece.id == piece_id:
                return piece
        return None


class SnapshotView(BaseModel):
    board: BoardView
    game_over: bool
    winner: str | None = None
    # ערך הכלים שכל צד אכל, כפי שנספר בשרת
    captured: dict = {"white": 0, "black": 0}

    @model_validator(mode='before')
    @classmethod
    def reshape(cls, data: dict) -> dict:
        return {
            "board": {
                "pieces": data["pieces"],
                "width": data["width"],
                "height": data["height"]
            },
            "game_over": data["game_over"],
            "winner": data["winner"],
            "captured": data.get("captured") or {"white": 0, "black": 0},
        }


def deserialize_snapshot(data: dict) -> SnapshotView:
    return SnapshotView.model_validate(data)


def _piece_from_event(event: dict) -> PieceView | None:
    """
    בונה ייצוג זמני של כלי מתוך אירוע תנועה, לשימוש כשהכלי לא נמצא ב-snapshot.

    נחוץ בעיקר לקפיצה: השרת מסיר את הכלי מהלוח למשך הקפיצה, ולכן הלקוח
    צריך מקור חלופי ל-kind ו-color כדי לבחור את הספרייט הנכון.
    מחזיר None אם השרת לא צירף את הפרטים (למשל אירוע מגרסה ישנה).
    """
    kind = event.get("piece_kind")
    color = event.get("piece_color")
    if not kind or not color:
        return None

    # בקפיצה יש row/col; בתנועה רגילה המיקום ההתחלתי הוא from_row/from_col.
    row = event.get("row", event.get("from_row", 0))
    col = event.get("col", event.get("from_col", 0))

    return PieceView.model_validate({
        "id": event["piece_id"],
        "kind": kind,
        "color": color,
        "row": row,
        "col": col,
        "cooldown": 0,
    })


def build_motion_states(motion_events: list, current_time_ms: int, snapshot) -> tuple[list, list]:
    states = []
    still_active = []

    HOLD_TIMEOUT_MS = 500  # מקסימום זמן המתנה לsnapshot — על אותה מכונה מגיע תוך <50ms

    for event in motion_events:
        elapsed = current_time_ms - event["start_time_ms"]
        is_jump = event.get("is_jump", False)
        piece = snapshot.board.get_piece_by_id(event["piece_id"])

        if piece is None:
            # הכלי לא נמצא ב-snapshot. המקרה השכיח הוא קפיצה: השרת מסיר את
            # הכלי מהלוח ב-start_jump_motion, ולכן כל עוד הוא באוויר הוא פשוט
            # לא קיים ב-snapshot. הרנדרר ניגש ל-state["piece"].id ולכן None
            # היה מפיל אותו ב-AttributeError.
            #
            # אם השרת שלח לנו את סוג וצבע הכלי, אפשר לבנות ייצוג זמני ולצייר
            # אותו באוויר — זה מה שמאפשר לקשת הקפיצה להיראות בכלל.
            piece = _piece_from_event(event)
            if piece is None:
                # אין מספיק מידע לצייר (אירוע ישן, או כלי שנאכל).
                # שומרים את האירוע פעיל למקרה שהכלי יחזור ב-snapshot הבא,
                # וזורקים אותו אחרי שפג תוקפו כדי שלא יצטבר לנצח.
                if elapsed < event["duration_ms"] + HOLD_TIMEOUT_MS:
                    still_active.append(event)
                continue

        if elapsed >= event["duration_ms"]:
            if is_jump or "to_row" not in event:
                # קפיצה: אין יעד מוגדר — פג תוקף אחרי 500ms נוספים
                if elapsed >= event["duration_ms"] + 500:
                    continue
                row = float(event["row"])
                col = float(event["col"])
            else:
                # תנועה רגילה: ממתינים עד שה-snapshot מאשר הגעה ליעד
                at_target = (
                    piece is not None
                    and piece.cell.row == event["to_row"]
                    and piece.cell.col == event["to_col"]
                )
                if at_target or elapsed >= event["duration_ms"] + HOLD_TIMEOUT_MS:
                    continue  # snapshot אישר / timeout — פג תוקף
                # מחזיקים ביעד עד שה-snapshot יגיע
                row = float(event["to_row"])
                col = float(event["to_col"])

            still_active.append(event)
            states.append({
                "piece": piece,
                "row": row,
                "col": col,
                "is_jump": is_jump,
                "jump_fraction": 0.0,
                "is_held": True  # כלי ביעד אבל מחכה לsnapshot — לא לנגן אנימציית הליכה
            })
            continue

        # תנועה עדיין פעילה — אינטרפולציה רגילה
        if is_jump:
            row = float(event["row"])
            col = float(event["col"])
            jump_fraction = interpolate_jump_fraction(
                event["start_time_ms"], event["duration_ms"], current_time_ms
            )
        else:
            row, col = interpolate_position(
                event["from_row"], event["from_col"],
                event["to_row"], event["to_col"],
                event["start_time_ms"], event["duration_ms"],
                current_time_ms
            )
            jump_fraction = 0.0

        still_active.append(event)
        states.append({
            "piece": piece,
            "row": row,
            "col": col,
            "is_jump": is_jump,
            "jump_fraction": jump_fraction
        })

    return states, still_active
