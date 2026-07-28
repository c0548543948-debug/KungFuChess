from server.schemas.game_schemas import GameStateSnapshot


def serialize_snapshot(game_state) -> dict:
    pieces = []
    for piece in game_state.board.get_all_pieces():
        pieces.append({
            "id": piece.id,
            "kind": piece.kind,
            "color": piece.color,
            "row": piece.cell.row,
            "col": piece.cell.col,
            "cooldown": piece.cooldown_remaining
        })
    snapshot = GameStateSnapshot(
        pieces=pieces,
        game_over=game_state.game_over,
        winner=game_state.winner,
        width=game_state.board.width,
        height=game_state.board.height,
        captured=dict(getattr(game_state, "captured", {"white": 0, "black": 0})),
    )
    return snapshot.model_dump()