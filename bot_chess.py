import json
import os
import queue
import random
import threading
import time
import tkinter as tk
import chess
from playwright.sync_api import sync_playwright

BRAIN_FILE = "cerebro_ajedrez.json"
TEMP_FILE = "cerebro_ajedrez.tmp.json"
LICHESS_URL = "https://lichess.org/"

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


class MascotOverlay:
    """Ventanita flotante (sin tablero web) para ver reacciones de Team c00lkid ⭐."""

    def __init__(self, event_queue, command_queue):
        self.event_queue = event_queue
        self.command_queue = command_queue
        self.root = tk.Tk()
        self.root.title("Team c00lkid ⭐ Reacciones")
        self.root.geometry("260x320+980+80")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#141418")

        self.canvas = tk.Canvas(self.root, width=220, height=195, bg="#141418", highlightthickness=0)
        self.canvas.pack(pady=(12, 4))

        self.body = self.canvas.create_oval(35, 18, 185, 168, fill="#ff1e1e", outline="#ff6b6b", width=3)
        # Ojos grandes negros + brillos en forma de corazón
        self.canvas.create_oval(64, 54, 102, 98, fill="#0c0c0f", outline="")
        self.canvas.create_oval(118, 54, 156, 98, fill="#0c0c0f", outline="")
        self.canvas.create_text(80, 72, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.canvas.create_text(134, 72, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        # Boca dinámica
        self.mouth = self.canvas.create_arc(86, 98, 134, 128, start=190, extent=160, style="arc", outline="#ffffff", width=3)
        # Texto del pecho
        self.canvas.create_text(110, 145, text="Team c00lkid ⭐", fill="#ffffff", font=("Segoe UI", 10, "bold"))

        self.status_lbl = tk.Label(
            self.root, text="Esperando Lichess...", bg="#1e1e26", fg="#fde68a",
            font=("Segoe UI", 10, "bold"), wraplength=230, pady=8
        )
        self.status_lbl.pack(fill="x", padx=12, pady=4)

        self.auto_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self.root, text="Auto-mover en Lichess", variable=self.auto_var,
            command=self._toggle_auto, bg="#141418", fg="#f4f4f6", selectcolor="#ff1e1e",
            activebackground="#141418", activeforeground="#ffffff"
        ).pack()

        tk.Button(
            self.root, text="Mover IA ahora", bg="#ff1e1e", fg="#ffffff",
            font=("Segoe UI", 9, "bold"), relief="flat", command=lambda: self.command_queue.put("step")
        ).pack(fill="x", padx=24, pady=(4, 10))

        self.root.after(100, self._poll_events)

    def _toggle_auto(self):
        self.command_queue.put(("auto", self.auto_var.get()))

    def set_mood(self, mood, text):
        self.status_lbl.config(text=text)
        self.canvas.delete(self.mouth)
        if mood == "happy":
            self.canvas.itemconfig(self.body, fill="#ff2424")
            self.mouth = self.canvas.create_arc(82, 92, 138, 130, start=180, extent=180, style="arc", outline="#ffffff", width=4)
        elif mood == "shock":
            self.canvas.itemconfig(self.body, fill="#ff4d4d")
            self.mouth = self.canvas.create_oval(98, 104, 122, 128, fill="#0c0c0f", outline="#ffffff", width=2)
        else:
            self.canvas.itemconfig(self.body, fill="#e61919")
            self.mouth = self.canvas.create_line(92, 114, 128, 114, fill="#ffffff", width=3)

    def _poll_events(self):
        try:
            while True:
                mood, text = self.event_queue.get_nowait()
                self.set_mood(mood, text)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def run(self):
        self.root.mainloop()


def read_lichess_moves(page):
    """Intenta leer las jugadas SAN visibles en la lista de Lichess."""
    js = """
    () => {
      const nodes = document.querySelectorAll('l4x kwdb, kwdb, .moves move, .t-view move');
      if (nodes.length) {
        return Array.from(nodes).map(n => n.textContent.trim()).filter(Boolean);
      }
      const fallback = Array.from(document.querySelectorAll('.moves *'))
        .filter(el => el.tagName.toLowerCase() === 'move')
        .map(el => el.textContent.trim())
        .filter(Boolean);
      return fallback;
    }
    """
    try:
        return page.evaluate(js) or []
    except Exception:
        return []


def square_to_coords(page, sq_name, orientation="white"):
    """Calcula el centro en píxeles de una casilla (ej. 'e2') sobre cg-board."""
    box = page.locator("cg-board").first.bounding_box()
    if not box:
        return None
    file_idx = ord(sq_name[0]) - ord("a")
    rank_idx = int(sq_name[1]) - 1
    if orientation == "white":
        col = file_idx
        row = 7 - rank_idx
    else:
        col = 7 - file_idx
        row = rank_idx
    sq_w = box["width"] / 8.0
    sq_h = box["height"] / 8.0
    return box["x"] + (col + 0.5) * sq_w, box["y"] + (row + 0.5) * sq_h


def play_move_on_lichess(page, move):
    uci = move.uci()
    from_sq, to_sq = uci[:2], uci[2:4]
    orientation = "black" if page.locator(".cg-wrap.orientation-black").count() > 0 else "white"
    c1 = square_to_coords(page, from_sq, orientation)
    c2 = square_to_coords(page, to_sq, orientation)
    if not c1 or not c2:
        return False
    page.mouse.click(c1[0], c1[1])
    time.sleep(0.08)
    page.mouse.click(c2[0], c2[1])
    return True


def lichess_worker(event_queue, command_queue):
    brain = load_brain()
    auto_play = False
    manual_step = False
    history = []
    last_seen_count = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-extensions", "--window-size=940,760"],
        )
        page = browser.new_page(viewport={"width": 920, "height": 720})
        page.goto(LICHESS_URL, wait_until="domcontentloaded")
        event_queue.put(("happy", "¡Lichess abierto! Entra a un tablero o IA."))

        while browser.is_connected():
            while not command_queue.empty():
                cmd = command_queue.get_nowait()
                if cmd == "step":
                    manual_step = True
                elif isinstance(cmd, tuple) and cmd[0] == "auto":
                    auto_play = cmd[1]
                    event_queue.put(("happy" if auto_play else "thinking",
                                     "Auto-mover ON" if auto_play else "Auto-mover PAUSA"))

            san_moves = read_lichess_moves(page)
            board = chess.Board()
            valid_history = []
            sync_ok = True
            for san in san_moves:
                try:
                    state_key = get_board_key(board)
                    turn = "w" if board.turn == chess.WHITE else "b"
                    mv = board.parse_san(san)
                    board.push(mv)
                    valid_history.append({"state": state_key, "move": san, "turn": turn})
                except Exception:
                    sync_ok = False
                    break

            if sync_ok and len(san_moves) != last_seen_count:
                last_seen_count = len(san_moves)
                history = valid_history
                if board.is_checkmate():
                    res = "b" if board.turn == chess.WHITE else "w"
                    brain["whiteWins" if res == "w" else "blackWins"] += 1
                    brain["games"] += 1
                    learn_from_game(brain, history, res)
                    save_brain(brain)
                    event_queue.put(("happy", "¡Jaque mate! Guardé en JSON ⭐"))
                elif board.is_check():
                    event_queue.put(("shock", "¡Jaque en el tablero! 🔥"))
                else:
                    event_queue.put(("thinking", f"Jugadas: {len(san_moves)} | Estados: {len(brain['qTable'])}"))

            if sync_ok and not board.is_game_over() and (auto_play or manual_step):
                manual_step = False
                move = choose_move(board, brain, epsilon=0.08)
                if move:
                    was_cap = board.is_capture(move)
                    san = board.san(move)
                    if play_move_on_lichess(page, move):
                        mood = "happy" if was_cap else "thinking"
                        msg = f"¡Capturé con {san}!" if was_cap else f"Jugando {san}..."
                        event_queue.put((mood, msg))
                        time.sleep(0.5)

            time.sleep(0.35)


def main():
    event_queue = queue.Queue()
    command_queue = queue.Queue()

    worker = threading.Thread(target=lichess_worker, args=(event_queue, command_queue), daemon=True)
    worker.start()

    overlay = MascotOverlay(event_queue, command_queue)
    overlay.run()


if __name__ == "__main__":
    # Para jugar en Lichess con reacciones:
    main()
    # Si quieres entrenar local como antes, comenta main() y usa:
    # train_games(1000)
