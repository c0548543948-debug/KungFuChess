import unittest
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../..'))

from client.state import ClientState


def board_with(pieces):
    state = ClientState()
    state.apply_snapshot({"pieces": pieces, "game_over": False, "winner": None,
                          "width": 8, "height": 8})
    return state


def p(pid, kind, color, row=0, col=0):
    return {"id": pid, "kind": kind, "color": color,
            "row": row, "col": col, "cooldown": 0}


class TestPlayersAndRatings(unittest.TestCase):
    def test_set_players_stores_names_and_ratings(self):
        state = ClientState()
        state.set_players("alice", "bob", {"white": 1200, "black": 1315})
        self.assertEqual(state.white_player, "alice")
        self.assertEqual(state.black_player, "bob")
        self.assertEqual(state.ratings["black"], 1315)

    def test_set_players_does_not_wipe_existing_on_partial_update(self):
        state = ClientState()
        state.set_players("alice", "bob", None)
        state.set_players(None, None, None)
        self.assertEqual(state.white_player, "alice")

    def test_hebrew_username_is_kept_intact(self):
        state = ClientState()
        state.set_players("רורו", "dana", None)
        self.assertEqual(state.white_player, "רורו")


class TestMoveLog(unittest.TestCase):
    def test_entries_are_numbered_in_order(self):
        state = ClientState()
        for cmd in ("WPe7e5", "BPd2d4", "WNb8c6"):
            state.add_move_log({"username": "u", "color": "white", "command": cmd})
        self.assertEqual([e["n"] for e in state.move_log], [1, 2, 3])
        self.assertEqual(state.move_log[-1]["command"], "WNb8c6")

    def test_jump_is_tagged(self):
        state = ClientState()
        state.add_move_log({"username": "u", "color": "black",
                            "command": "BQd1", "kind": "jump"})
        self.assertEqual(state.move_log[0]["kind"], "jump")


def full_army(color, row):
    """צבא שלם של צד אחד — שווה 39 נקודות."""
    back = ["rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook"]
    pieces = [p(f"{color}{i}", k, color, row, i) for i, k in enumerate(back)]
    pawn_row = row - 1 if row == 7 else row + 1
    pieces += [p(f"{color}p{i}", "pawn", color, pawn_row, i) for i in range(8)]
    return pieces


class TestRemainingMaterial(unittest.TestCase):
    def test_full_army_is_39(self):
        state = board_with(full_army("white", 7))
        self.assertEqual(state.remaining_material()["white"], state.FULL_ARMY)
        self.assertEqual(state.FULL_ARMY, 39)

    def test_values_follow_standard_weights(self):
        state = board_with([
            p("a", "queen", "white", 0, 0),      # 9
            p("b", "rook", "white", 0, 1),       # 5
            p("c", "pawn", "black", 1, 0),       # 1
            p("d", "knight", "black", 1, 1),     # 3
        ])
        self.assertEqual(state.remaining_material(), {"white": 14, "black": 4})

    def test_king_is_not_counted(self):
        state = board_with([p("k", "king", "white", 0, 4)])
        self.assertEqual(state.remaining_material()["white"], 0)


def board_with_captured(pieces, captured):
    """מצב לקוח עם ספירת אכילות כפי שהיא מגיעה מהשרת."""
    state = ClientState()
    state.apply_snapshot({"pieces": pieces, "game_over": False, "winner": None,
                          "width": 8, "height": 8, "captured": captured})
    return state


class TestScore(unittest.TestCase):
    """
    הניקוד: כל צד מתחיל ב-39 ויורד בערך כל כלי שנאכל לו.
    מחושב ממונה האכילות של השרת ולא מהלוח, כי הכתרת רגלי מנפחת את
    החומר שעל הלוח מעל 39 ומקלקלת כל ספירה מסוג "כמה נשאר".
    """

    def test_both_sides_start_at_39(self):
        state = board_with(full_army("white", 7) + full_army("black", 0))
        self.assertEqual(state.material(), {"white": 39, "black": 39})

    def test_score_drops_by_value_of_lost_pieces(self):
        # לבן אכל 5 משחור, שחור אכל 8 מלבן
        state = board_with_captured([], {"white": 5, "black": 8})
        self.assertEqual(state.material(), {"white": 31, "black": 34})

    def test_difference_reflects_the_lead(self):
        state = board_with_captured([], {"white": 5, "black": 8})
        score = state.material()
        self.assertEqual(score["black"] - score["white"], 3)

    def test_captured_value_is_still_available(self):
        state = board_with_captured([], {"white": 5, "black": 8})
        self.assertEqual(state.captured_value(), {"white": 5, "black": 8})

    def test_promotion_never_pushes_score_above_39(self):
        # ללבן חומר של יותר מ-39 על הלוח בעקבות הכתרה, אבל הניקוד
        # נקבע לפי אכילות בלבד ולכן נשאר 39.
        board = full_army("white", 7) + full_army("black", 0)
        board = [dict(pc, kind="queen") if pc["id"] == "whitep0" else pc
                 for pc in board]
        state = board_with_captured(board, {"white": 0, "black": 0})
        self.assertGreater(state.remaining_material()["white"], state.FULL_ARMY)
        self.assertEqual(state.material()["white"], 39)

    def test_score_never_goes_negative(self):
        state = board_with_captured([], {"white": 99, "black": 99})
        self.assertEqual(state.material(), {"white": 0, "black": 0})

    def test_missing_field_defaults_to_full_score(self):
        # תאימות לאחור מול snapshot שנשלח בלי השדה
        self.assertEqual(board_with([]).material(), {"white": 39, "black": 39})

    def test_no_snapshot_yet(self):
        self.assertEqual(ClientState().material(), {"white": 39, "black": 39})


class TestLoginRetry(unittest.TestCase):
    def test_login_error_starts_empty(self):
        self.assertIsNone(ClientState().login_error)

    def test_login_error_can_be_recorded_and_cleared(self):
        state = ClientState()
        state.login_error = "סיסמה שגויה"
        self.assertFalse(state.login_ok)
        state.login_ok, state.login_error = True, None
        self.assertTrue(state.login_ok)


class TestNewGameReset(unittest.TestCase):
    def setUp(self):
        self.state = board_with([p("a", "pawn", "white", 6, 0)])
        self.state.username = "רורו"
        self.state.rating = 1250
        self.state.login_ok = True
        self.state.room_id = "7"
        self.state.room_role = "white"
        self.state.game_started = True
        self.state.game_over_info = {"winner": "dana", "reason": "resign"}
        self.state.set_players("רורו", "dana", {"white": 1250, "black": 1300})
        self.state.add_move_log({"username": "רורו", "color": "white",
                                 "command": "WPe7e5"})
        self.state.reset_for_new_game()

    def test_game_state_is_cleared(self):
        self.assertIsNone(self.state.snapshot)
        self.assertIsNone(self.state.room_id)
        self.assertFalse(self.state.game_started)
        self.assertIsNone(self.state.game_over_info)
        self.assertEqual(self.state.move_log, [])
        self.assertIsNone(self.state.white_player)

    def test_session_is_preserved(self):
        # שם המשתמש, הדירוג והחיבור שורדים בין משחקים
        self.assertEqual(self.state.username, "רורו")
        self.assertEqual(self.state.rating, 1250)
        self.assertTrue(self.state.login_ok)

    def test_not_game_over_after_reset(self):
        self.assertFalse(self.state.is_game_over)


if __name__ == "__main__":
    unittest.main()
