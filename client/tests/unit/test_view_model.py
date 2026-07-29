import unittest
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../..'))

from client.state import ClientState
from client.view_model import ViewModel
from client.ui.effects import Effects
from engine.model.position import Position


def make_state(role="white", pieces=None):
    """מצב לקוח עם לוח קטן ונשלט."""
    state = ClientState()
    state.room_role = role
    state.apply_snapshot({
        "pieces": pieces if pieces is not None else [],
        "game_over": False, "winner": None, "width": 8, "height": 8,
    })
    return state


def piece(pid, kind, color, row, col, cooldown=0):
    return {"id": pid, "kind": kind, "color": color,
            "row": row, "col": col, "cooldown": cooldown}


class TestSelection(unittest.TestCase):
    def setUp(self):
        # לבן בשורה 6 (בפרויקט שורה 0 היא הצד השחור), שחור בשורה 1
        self.state = make_state("white", [
            piece("wP", "pawn", "white", 6, 4),
            piece("bP", "pawn", "black", 1, 4),
            piece("wR", "rook", "white", 7, 0, cooldown=2000),
        ])
        self.vm = ViewModel(self.state)

    def test_can_select_own_piece(self):
        p = self.state.board.get_piece_at(Position(6, 4))
        self.assertTrue(self.vm.can_select(p))

    def test_cannot_select_enemy_piece(self):
        p = self.state.board.get_piece_at(Position(1, 4))
        self.assertFalse(self.vm.can_select(p))

    def test_cannot_select_piece_in_cooldown(self):
        p = self.state.board.get_piece_at(Position(7, 0))
        self.assertFalse(self.vm.can_select(p))

    def test_viewer_cannot_select_anything(self):
        self.state.room_role = "viewer"
        p = self.state.board.get_piece_at(Position(6, 4))
        self.assertFalse(self.vm.can_select(p))

    def test_clicking_own_piece_selects_it(self):
        msg, err = self.vm.on_click(Position(6, 4), is_double=False)
        self.assertIsNone(msg)
        self.assertEqual(self.vm.selected, Position(6, 4))

    def test_clicking_enemy_piece_is_rejected_locally(self):
        msg, err = self.vm.on_click(Position(1, 4), is_double=False)
        self.assertIsNone(msg)          # שום דבר לא נשלח לשרת
        self.assertEqual(err, "זה לא הכלי שלך")


class TestLegalTargets(unittest.TestCase):
    def setUp(self):
        self.state = make_state("white", [piece("wP", "pawn", "white", 6, 4)])
        self.vm = ViewModel(self.state)

    def test_no_targets_without_selection(self):
        self.assertEqual(self.vm.legal_targets(), [])

    def test_pawn_targets_computed_from_engine_rules(self):
        self.vm.on_click(Position(6, 4), is_double=False)
        targets = {(t.row, t.col) for t in self.vm.legal_targets()}
        # לבן מתקדם כלפי מטה במספור (row קטן), כולל צעד כפול מהשורה ההתחלתית
        self.assertEqual(targets, {(5, 4), (4, 4)})

    def test_illegal_target_is_not_sent_to_server(self):
        self.vm.on_click(Position(6, 4), is_double=False)
        msg, err = self.vm.on_click(Position(3, 0), is_double=False)   # רגלי לא הולך לשם
        self.assertIsNone(msg)
        self.assertEqual(err, "מהלך לא חוקי")

    def test_legal_target_builds_command(self):
        self.vm.on_click(Position(6, 4), is_double=False)
        msg, err = self.vm.on_click(Position(5, 4), is_double=False)
        self.assertIsNone(err)
        self.assertEqual(msg["type"], "move")


class TestCommandFormat(unittest.TestCase):
    """שקופית 2: הפקודה בפורמט WQe2e5."""

    def setUp(self):
        self.state = make_state("white", [
            piece("wQ", "queen", "white", 6, 4),
            piece("bN", "knight", "black", 1, 1),
        ])
        self.vm = ViewModel(self.state)

    def test_move_command_has_color_and_kind_prefix(self):
        # שורה 6 היא דרגה 2 בשחמט, שורה 5 היא דרגה 3
        self.vm.on_click(Position(6, 4), is_double=False)
        msg, _ = self.vm.on_click(Position(5, 4), is_double=False)
        self.assertEqual(msg["command"], "WQe2e3")

    def test_jump_command_has_prefix(self):
        msg, _ = self.vm.on_click(Position(6, 4), is_double=True)
        self.assertEqual(msg["type"], "jump")
        self.assertEqual(msg["command"], "WQe2")

    def test_pos_to_str_matches_standard_chess(self):
        """
        שורה 0 במערך היא הצד השחור, ולכן היא דרגה 8.
        קודם לכן ההמרה הייתה row + 1 והלוח יצא הפוך משחמט תקני.
        """
        self.assertEqual(ViewModel.pos_to_str(Position(0, 0)), "a8")   # צריח שחור
        self.assertEqual(ViewModel.pos_to_str(Position(1, 4)), "e7")   # רגלי שחור
        self.assertEqual(ViewModel.pos_to_str(Position(6, 4)), "e2")   # רגלי לבן
        self.assertEqual(ViewModel.pos_to_str(Position(7, 0)), "a1")   # צריח לבן


class TestClientState(unittest.TestCase):
    def test_my_color_none_for_viewer(self):
        state = make_state("viewer")
        self.assertIsNone(state.my_color)
        self.assertTrue(state.is_viewer)

    def test_my_color_for_player(self):
        self.assertEqual(make_state("black").my_color, "black")

    def test_room_ack_success_then_reset(self):
        state = ClientState()
        state.room_ack = True
        self.assertTrue(state.consume_room_ack())
        self.assertFalse(state.room_ack)

    def test_room_ack_failure(self):
        state = ClientState()
        state.fail_room("חדר לא קיים")
        self.assertFalse(state.consume_room_ack())
        self.assertEqual(state.last_room_error, "חדר לא קיים")

    def test_game_over_from_event(self):
        state = make_state()
        self.assertFalse(state.is_game_over)
        state.game_over_info = {"winner": "alice", "reason": "resign"}
        self.assertTrue(state.is_game_over)
        self.assertEqual(state.winner, "alice")


class TestEffects(unittest.TestCase):
    def test_jump_arc_peaks_in_the_middle(self):
        fx = Effects()
        self.assertEqual(fx.jump_row_offset(0.0), 0.0)
        self.assertEqual(fx.jump_row_offset(1.0), 0.0)
        self.assertLess(fx.jump_row_offset(0.5), fx.jump_row_offset(0.25))

    def test_toast_expires(self):
        fx = Effects()
        fx.toast("שלום", duration_ms=100)
        now = int(__import__("time").time() * 1000)
        self.assertIn("שלום", fx.active_toasts(now))
        self.assertEqual(fx.active_toasts(now + 200), [])

    def test_duplicate_toast_is_refreshed_not_stacked(self):
        fx = Effects()
        fx.toast("שוב")
        fx.toast("שוב")
        now = int(__import__("time").time() * 1000)
        self.assertEqual(len(fx.active_toasts(now)), 1)


if __name__ == "__main__":
    unittest.main()
