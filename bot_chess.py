import json
import os
import random
import chess

BRAIN_FILE = "cerebro_ajedrez.json"
TEMP_FILE = "cerebro_ajedrez.tmp.json"

PIECE_VALUES = {
    chess.PAWN: 1.0,
    chess.KNIGHT: 3.0,
    chess.BISHOP: 3.2,
    chess.ROOK: 5.0,
    chess.QUEEN: 9.0,
    chess.KING: 0.0,
}

def default_brain():
    return {
        "version": 2,
        "qTable": {},
        "games": 0,
        "whiteWins": 0,
        "blackWins": 0,
        "draws": 0,
    }

def load_brain(path=BRAIN_FILE):
    if not os.path.exists(path):
        return default_brain()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    base = default_brain()
    base.update({k: v for k, v in data.items() if k in base})
    if not isinstance(base["qTable"], dict):
        base["qTable"] = {}
    return base

def save_brain(brain, path=BRAIN_FILE):
    with open(TEMP_FILE, "w", encoding="utf-8") as f:
        json.dump(brain, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(TEMP_FILE, path)

def get_board_key(board):
    parts = board.fen().split(" ")
    return f"{parts[0]} {parts[1]}"

def evaluate_move_heuristic(board, move):
    score = 0.0
    if board.is_capture(move):
        captured = board.piece_at(move.to_square)
        if captured:
            score += PIECE_VALUES.get(captured.piece_type, 0.0) * 0.45
        elif board.is_en_passant(move):
            score += 0.45
    if move.promotion:
        score += PIECE_VALUES.get(move.promotion, 0.0) * 0.6
    board.push(move)
    if board.is_checkmate():
        score += 100.0
    elif board.is_check():
        score += 0.25
    board.pop()
    return score

def choose_move(board, brain, epsilon=0.15):
    moves = list(board.legal_moves)
    if not moves:
        return None

    state = get_board_key(board)
    state_q = brain["qTable"].get(state, {})

    if random.random() < epsilon:
        return random.choice(moves)

    best_move = moves[0]
    best_score = -float("inf")

    for move in moves:
        san = board.san(move)
        learned = float(state_q.get(san, 0.0))
        heuristic = evaluate_move_heuristic(board, move)
        total = learned + heuristic + random.uniform(0.0, 0.02)
        if total > best_score:
            best_score = total
            best_move = move

    return best_move

def learn_from_game(brain, history, result, max_states=150000):
    if not history:
        return
    learning_rate = 0.18
    total = len(history)
    q_table = brain["qTable"]

    for idx, step in enumerate(history):
        state = step["state"]
        move_san = step["move"]
        turn = step["turn"]

        if state not in q_table:
            if len(q_table) >= max_states:
                continue
            q_table[state] = {}

        if result == "w":
            reward = 1.0 if turn == "w" else -1.0
        elif result == "b":
            reward = 1.0 if turn == "b" else -1.0
        else:
            reward = -0.15

        weight = 0.35 + 0.65 * ((idx + 1) / total)
        target = reward * weight
        current = float(q_table[state].get(move_san, 0.0))
        q_table[state][move_san] = round(current + learning_rate * (target - current), 4)

def train_games(num_games=1000, batch_save=100):
    brain = load_brain()
    print(f"Cerebro listo. Partidas acumuladas: {brain['games']}")

    for i in range(num_games):
        board = chess.Board()
        history = []
        epsilon = max(0.05, 0.25 - (brain["games"] * 0.0001))

        while not board.is_game_over() and len(history) < 160:
            state = get_board_key(board)
            turn = "w" if board.turn == chess.WHITE else "b"
            move = choose_move(board, brain, epsilon)
            if not move:
                break
            san = board.san(move)
            board.push(move)
            history.append({"state": state, "move": san, "turn": turn})

        if board.is_checkmate():
            result = "b" if board.turn == chess.WHITE else "w"
            brain["whiteWins" if result == "w" else "blackWins"] += 1
        else:
            result = "d"
            brain["draws"] += 1

        brain["games"] += 1
        learn_from_game(brain, history, result)

        if (i + 1) % batch_save == 0:
            save_brain(brain)
            print(f"[{i + 1}/{num_games}] Total: {brain['games']} | Estados: {len(brain['qTable'])}")

    save_brain(brain)
    print(f"Listo. '{BRAIN_FILE}' actualizado.")

if __name__ == "__main__":
    train_games(1000)
