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
    """Ventanita flotante (sin tablero web) para ver reacciones y pensamientos de Team c00lkid ⭐."""

    def __init__(self, event_queue, command_queue):
        self.event_queue = event_queue
        self.command_queue = command_queue
        self.root = tk.Tk()
        self.root.title("Team c00lkid ⭐ Reacciones")
        self.root.geometry("280x395+980+70")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#141418")

        self.canvas = tk.Canvas(self.root, width=230, height=195, bg="#141418", highlightthickness=0)
        self.canvas.pack(pady=(10, 4))

        self.mood = "thinking"
        self.tick = 0
        self.body_color = "#e61919"

        self.body = self.canvas.create_oval(40, 20, 190, 170, fill=self.body_color, outline="#ff6b6b", width=3)
        self.eye_l = self.canvas.create_oval(69, 56, 107, 100, fill="#0c0c0f", outline="")
        self.eye_r = self.canvas.create_oval(123, 56, 161, 100, fill="#0c0c0f", outline="")
        self.heart_l = self.canvas.create_text(85, 74, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.heart_r = self.canvas.create_text(139, 74, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.mouth = self.canvas.create_line(97, 116, 133, 116, fill="#ffffff", width=3)
        self.chest = self.canvas.create_text(115, 147, text="Team c00lkid ⭐", fill="#ffffff", font=("Segoe UI", 10, "bold"))

        self.status_lbl = tk.Label(
            self.root, text="Esperando Lichess...", bg="#1e1e26", fg="#fde68a",
            font=("Segoe UI", 10, "bold"), wraplength=250, pady=6
        )
        self.status_lbl.pack(fill="x", padx=12, pady=(4, 2))

        self.thought_lbl = tk.Label(
            self.root, text="Pensamiento: listo para analizar.", bg="#252530", fg="#d4d4d8",
            font=("Segoe UI", 9), wraplength=250, justify="left", padx=8, pady=6
        )
        self.thought_lbl.pack(fill="x", padx=12, pady=(2, 6))

        self.meta_lbl = tk.Label(
            self.root, text="Partidas: 0 | Estados: 0", bg="#141418", fg="#9ca3af",
            font=("Segoe UI", 8)
        )
        self.meta_lbl.pack()

        self.auto_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self.root, text="Auto-mover en Lichess", variable=self.auto_var,
            command=self._toggle_auto, bg="#141418", fg="#f4f4f6", selectcolor="#ff1e1e",
            activebackground="#141418", activeforeground="#ffffff"
        ).pack(pady=(4, 0))

        tk.Button(
            self.root, text="Mover IA ahora", bg="#ff1e1e", fg="#ffffff",
            font=("Segoe UI", 9, "bold"), relief="flat", command=lambda: self.command_queue.put("step")
        ).pack(fill="x", padx=28, pady=(6, 10))

        self.root.after(80, self._poll_events)
        self.root.after(80, self._animate)

    def _toggle_auto(self):
        self.command_queue.put(("auto", self.auto_var.get()))

    def _draw_mouth(self, dy):
        self.canvas.delete(self.mouth)
        if self.mood == "happy":
            self.mouth = self.canvas.create_arc(
                87, 94 + dy, 143, 132 + dy, start=180, extent=180, style="arc", outline="#ffffff", width=4
            )
        elif self.mood == "shock":
            self.mouth = self.canvas.create_oval(
                103, 106 + dy, 127, 130 + dy, fill="#0c0c0f", outline="#ffffff", width=2
            )
        elif self.mood == "sad":
            self.mouth = self.canvas.create_arc(
                90, 114 + dy, 140, 140 + dy, start=0, extent=180, style="arc", outline="#ffffff", width=3
            )
        else:
            self.mouth = self.canvas.create_line(
                97, 116 + dy, 133, 116 + dy, fill="#ffffff", width=3
            )

    def _animate(self):
        self.tick += 1
        bob = int(round(4 * (1 if (self.tick // 6) % 2 == 0 else -1))) if self.mood in ("happy", "shock") else int(round(2 * (1 if (self.tick // 10) % 2 == 0 else -1)))
        tilt = -4 if self.mood == "thinking" and (self.tick // 12) % 2 == 0 else 0

        self.canvas.coords(self.body, 40 + tilt, 20 + bob, 190 + tilt, 170 + bob)
        self.canvas.coords(self.eye_l, 69 + tilt, 56 + bob, 107 + tilt, 100 + bob)
        self.canvas.coords(self.eye_r, 123 + tilt, 56 + bob, 161 + tilt, 100 + bob)
        self.canvas.coords(self.heart_l, 85 + tilt, 74 + bob)
        self.canvas.coords(self.heart_r, 139 + tilt, 74 + bob)
        self.canvas.coords(self.chest, 115 + tilt, 147 + bob)
        self._draw_mouth(bob)
        self.root.after(90, self._animate)

    def apply_event(self, payload):
        mood = payload.get("mood", "thinking")
        text = payload.get("text", "")
        thought = payload.get("thought", "")
        games = payload.get("games")
        states = payload.get("states")

        self.mood = mood
        self.status_lbl.config(text=text)
        if thought:
            self.thought_lbl.config(text=f"Pensamiento: {thought}")
        if games is not None and states is not None:
            self.meta_lbl.config(text=f"Partidas: {games} | Estados: {states}")

        if mood == "happy":
            self.body_color = "#ff2424"
        elif mood == "shock":
            self.body_color = "#ff4d4d"
        elif mood == "sad":
            self.body_color = "#991b1b"
        else:
            self.body_color = "#e61919"
        self.canvas.itemconfig(self.body, fill=self.body_color)

    def _poll_events(self):
        try:
            while True:
                payload = self.event_queue.get_nowait()
                if isinstance(payload, dict):
                    self.apply_event(payload)
                elif isinstance(payload, tuple) and len(payload) == 2:
                    self.apply_event({"mood": payload[0], "text": payload[1]})
        except queue.Empty:
            pass
        self.root.after(90, self._poll_events)

    def run(self):
        self.root.mainloop()


def inject_visual_cursor(page):
    """Dibuja un cursor rojo visible de Team c00lkid ⭐ dentro de la página de Lichess."""
    js = """
    () => {
      if (document.getElementById('c00lkid-cursor')) return;
      const cur = document.createElement('div');
      cur.id = 'c00lkid-cursor';
      cur.innerHTML = '⭐';
      cur.style.cssText = [
        'position:fixed',
        'left:80px',
        'top:80px',
        'width:26px',
        'height:26px',
        'border-radius:50%',
        'background:#ff1e1e',
        'color:#fff',
        'display:flex',
        'align-items:center',
        'justify-content:center',
        'font-size:14px',
        'box-shadow:0 0 12px rgba(255,30,30,0.95)',
        'border:2px solid #ffffff',
        'pointer-events:none',
        'z-index:999999',
        'transform:translate(-50%,-50%)',
        'transition:transform 0.08s ease'
      ].join(';');
      document.body.appendChild(cur);

      const tag = document.createElement('div');
      tag.id = 'c00lkid-cursor-tag';
      tag.textContent = 'c00lkid';
      tag.style.cssText = [
        'position:fixed',
        'left:96px',
        'top:62px',
        'background:#141418',
        'color:#fde68a',
        'padding:2px 6px',
        'border-radius:6px',
        'font-size:11px',
        'font-weight:700',
        'border:1px solid #ff1e1e',
        'pointer-events:none',
        'z-index:999999',
        'white-space:nowrap'
      ].join(';');
      document.body.appendChild(tag);

      window.addEventListener('mousemove', (e) => {
        cur.style.left = e.clientX + 'px';
        cur.style.top = e.clientY + 'px';
        tag.style.left = (e.clientX + 16) + 'px';
        tag.style.top = (e.clientY - 18) + 'px';
      }, { passive: true });
    }
    """
    try:
        page.evaluate(js)
    except Exception:
        pass


def move_cursor_smooth(page, x, y, steps=14):
    try:
        page.mouse.move(x, y, steps=steps)
        page.evaluate(
            """([px, py]) => {
              const cur = document.getElementById('c00lkid-cursor');
              const tag = document.getElementById('c00lkid-cursor-tag');
              if (cur) { cur.style.left = px + 'px'; cur.style.top = py + 'px'; }
              if (tag) { tag.style.left = (px + 16) + 'px'; tag.style.top = (py - 18) + 'px'; }
            }""",
            [x, y],
        )
    except Exception:
        pass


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


def describe_move_thought(board, move, brain):
    state = get_board_key(board)
    learned = float(brain["qTable"].get(state, {}).get(board.san(move), 0.0))
    heur = evaluate_move_heuristic(board, move)
    reasons = []
    if heur >= 90.0:
        reasons.append("¡veo mate!")
    elif board.is_capture(move):
        reasons.append("captura")
    board.push(move)
    if board.is_check():
        reasons.append("jaque")
    board.pop()
    if not reasons:
        reasons.append("desarrollo/control")
    return f"{board.san(move)} ({', '.join(reasons)} | Q={learned:+.2f}, H={heur:+.2f})"


def play_move_on_lichess(page, move):
    uci = move.uci()
    from_sq, to_sq = uci[:2], uci[2:4]
    orientation = "black" if page.locator(".cg-wrap.orientation-black").count() > 0 else "white"
    c1 = square_to_coords(page, from_sq, orientation)
    c2 = square_to_coords(page, to_sq, orientation)
    if not c1 or not c2:
        return False
    inject_visual_cursor(page)
    move_cursor_smooth(page, c1[0], c1[1], steps=14)
    time.sleep(0.08)
    page.mouse.down()
    time.sleep(0.06)
    page.mouse.up()
    time.sleep(0.12)
    move_cursor_smooth(page, c2[0], c2[1], steps=16)
    time.sleep(0.08)
    page.mouse.down()
    time.sleep(0.06)
    page.mouse.up()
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
        inject_visual_cursor(page)
        event_queue.put({
            "mood": "happy",
            "text": "¡Lichess abierto! Entra a un tablero o IA.",
            "thought": "Cursor c00lkid activo en la página.",
            "games": brain["games"],
            "states": len(brain["qTable"]),
        })

        while browser.is_connected():
            inject_visual_cursor(page)

            while not command_queue.empty():
                cmd = command_queue.get_nowait()
                if cmd == "step":
                    manual_step = True
                elif isinstance(cmd, tuple) and cmd[0] == "auto":
                    auto_play = cmd[1]
                    event_queue.put({
                        "mood": "happy" if auto_play else "thinking",
                        "text": "Auto-mover ON" if auto_play else "Auto-mover PAUSA",
                        "thought": "Esperando turno en el tablero..." if auto_play else "En pausa.",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                    })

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
                    event_queue.put({
                        "mood": "happy",
                        "text": "¡Jaque mate! Guardé en JSON ⭐",
                        "thought": f"Partida cerrada ({res}). Aprendizaje guardado.",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                    })
                elif board.is_check():
                    event_queue.put({
                        "mood": "shock",
                        "text": "¡Jaque en el tablero! 🔥",
                        "thought": "El rey está bajo presión, hay que responder bien.",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                    })
                else:
                    event_queue.put({
                        "mood": "thinking",
                        "text": f"Jugadas: {len(san_moves)} | Estados: {len(brain['qTable'])}",
                        "thought": f"Leyendo posición ({'Blancas' if board.turn == chess.WHITE else 'Negras'}).",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                    })

            if sync_ok and not board.is_game_over() and (auto_play or manual_step):
                manual_step = False
                move = choose_move(board, brain, epsilon=0.08)
                if move:
                    thought = describe_move_thought(board, move, brain)
                    think_time = random.uniform(0.65, 1.55)
                    event_queue.put({
                        "mood": "thinking",
                        "text": f"Pensando ({think_time:.1f}s)...",
                        "thought": thought,
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                    })
                    # Pasea el cursor un poco mientras "piensa"
                    box = page.locator("cg-board").first.bounding_box()
                    if box:
                        rx = box["x"] + random.uniform(0.2, 0.8) * box["width"]
                        ry = box["y"] + random.uniform(0.2, 0.8) * box["height"]
                        move_cursor_smooth(page, rx, ry, steps=10)
                    time.sleep(think_time)

                    # Re-sincronizar por si cambió el tablero durante la pausa
                    fresh_moves = read_lichess_moves(page)
                    if len(fresh_moves) == len(san_moves):
                        was_cap = board.is_capture(move)
                        san = board.san(move)
                        if play_move_on_lichess(page, move):
                            mood = "happy" if was_cap else "thinking"
                            msg = f"¡Capturé con {san}!" if was_cap else f"Jugando {san}..."
                            event_queue.put({
                                "mood": mood,
                                "text": msg,
                                "thought": thought,
                                "games": brain["games"],
                                "states": len(brain["qTable"]),
                            })
                            time.sleep(0.45)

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
