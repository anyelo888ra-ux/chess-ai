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
LOG_FILE = "log_pensamientos.txt"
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
        "version": 3,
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


def append_log(line):
    stamp = time.strftime("%H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{stamp}] {line}\n")
    except Exception:
        pass


def get_board_key(board):
    parts = board.fen().split(" ")
    return f"{parts[0]} {parts[1]}"


def evaluate_position(board, perspective):
    """Evaluación estática desde la perspectiva del jugador indicado."""
    if board.is_checkmate():
        return -100000.0 if board.turn == perspective else 100000.0
    if board.is_game_over():
        return 0.0

    score = 0.0
    for square, piece in board.piece_map().items():
        sign = 1.0 if piece.color == perspective else -1.0
        value = PIECE_VALUES.get(piece.piece_type, 0.0)
        file_idx = chess.square_file(square)
        rank_idx = chess.square_rank(square)
        center = 3.5 - (abs(3.5 - file_idx) + abs(3.5 - rank_idx)) / 2.0

        positional = 0.0
        if piece.piece_type == chess.PAWN:
            advance = rank_idx if piece.color == chess.WHITE else 7 - rank_idx
            positional = advance * 0.08
        elif piece.piece_type in (chess.KNIGHT, chess.BISHOP):
            positional = center * 0.12
        elif piece.piece_type == chess.QUEEN:
            positional = center * 0.035

        score += sign * (value + positional)

    if board.is_check():
        score += -0.35 if board.turn == perspective else 0.35
    return score


def move_order_score(board, move):
    """Prioriza capturas valiosas, promociones y jaques para podar mejor."""
    score = 0.0
    if board.is_capture(move):
        victim = board.piece_at(move.to_square)
        if victim:
            score += 10 * PIECE_VALUES.get(victim.piece_type, 0.0)
        elif board.is_en_passant(move):
            score += 10.0
        attacker = board.piece_at(move.from_square)
        if attacker:
            score -= PIECE_VALUES.get(attacker.piece_type, 0.0)
    if move.promotion:
        score += 80.0 + PIECE_VALUES.get(move.promotion, 0.0)
    board.push(move)
    if board.is_checkmate():
        score += 10000.0
    elif board.is_check():
        score += 0.5
    board.pop()
    return score


def minimax(board, depth, alpha, beta, perspective):
    if depth <= 0 or board.is_game_over():
        return evaluate_position(board, perspective)

    maximizing = board.turn == perspective
    moves = sorted(
        board.legal_moves,
        key=lambda move: move_order_score(board, move),
        reverse=True,
    )
    if not moves:
        return evaluate_position(board, perspective)

    best = -float("inf") if maximizing else float("inf")
    for move in moves:
        board.push(move)
        value = minimax(board, depth - 1, alpha, beta, perspective)
        board.pop()

        if maximizing:
            best = max(best, value)
            alpha = max(alpha, best)
        else:
            best = min(best, value)
            beta = min(beta, best)

        if beta <= alpha:
            break
    return best


def choose_move(board, brain, epsilon=0.15, depth=2):
    """Elige una jugada legal mediante Minimax + Alpha-Beta y memoria Q."""
    moves = list(board.legal_moves)
    if not moves:
        return None

    state_q = brain["qTable"].get(get_board_key(board), {})
    if epsilon > 0 and random.random() < epsilon:
        return random.choice(moves)

    perspective = board.turn
    best_move = None
    best_score = -float("inf")
    search_depth = max(1, min(int(depth), 3))

    for move in sorted(moves, key=lambda m: move_order_score(board, m), reverse=True):
        san = board.san(move)
        board.push(move)
        score = minimax(board, search_depth - 1, -float("inf"), float("inf"), perspective)
        board.pop()
        score += float(state_q.get(san, 0.0)) * 0.03
        if score > best_score:
            best_score = score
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
        self.root.geometry("295x455+980+60")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#141418")

        self.canvas = tk.Canvas(self.root, width=230, height=185, bg="#141418", highlightthickness=0)
        self.canvas.pack(pady=(8, 2))

        self.mood = "thinking"
        self.tick = 0
        self.body_color = "#e61919"

        self.body = self.canvas.create_oval(40, 16, 190, 166, fill=self.body_color, outline="#ff6b6b", width=3)
        self.eye_l = self.canvas.create_oval(69, 52, 107, 96, fill="#0c0c0f", outline="")
        self.eye_r = self.canvas.create_oval(123, 52, 161, 96, fill="#0c0c0f", outline="")
        self.heart_l = self.canvas.create_text(85, 70, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.heart_r = self.canvas.create_text(139, 70, text="♥", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.mouth = self.canvas.create_line(97, 112, 133, 112, fill="#ffffff", width=3)
        self.chest = self.canvas.create_text(115, 143, text="Team c00lkid ⭐", fill="#ffffff", font=("Segoe UI", 10, "bold"))

        self.status_lbl = tk.Label(
            self.root, text="Esperando Lichess...", bg="#1e1e26", fg="#fde68a",
            font=("Segoe UI", 10, "bold"), wraplength=265, pady=5
        )
        self.status_lbl.pack(fill="x", padx=12, pady=(2, 2))

        self.thought_lbl = tk.Label(
            self.root, text="Pensamiento: listo para analizar.", bg="#252530", fg="#d4d4d8",
            font=("Segoe UI", 9), wraplength=265, justify="left", padx=8, pady=5
        )
        self.thought_lbl.pack(fill="x", padx=12, pady=(2, 4))

        self.meta_lbl = tk.Label(
            self.root, text="Partidas: 0 | Estados: 0 | Lado: ?", bg="#141418", fg="#9ca3af",
            font=("Segoe UI", 8)
        )
        self.meta_lbl.pack()

        side_frame = tk.Frame(self.root, bg="#141418")
        side_frame.pack(pady=(4, 2))
        tk.Label(side_frame, text="Lado:", bg="#141418", fg="#e4e4e7", font=("Segoe UI", 8, "bold")).pack(side="left", padx=3)
        self.side_var = tk.StringVar(value="auto")
        for val, lbl in [("auto", "Auto"), ("white", "Blancas"), ("black", "Negras"), ("off", "Mirar")]:
            tk.Radiobutton(
                side_frame, text=lbl, variable=self.side_var, value=val,
                command=self._change_side, bg="#141418", fg="#f4f4f6", selectcolor="#ff1e1e",
                activebackground="#141418", activeforeground="#ffffff", font=("Segoe UI", 8)
            ).pack(side="left")

        self.auto_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self.root, text="Auto-mover en mi turno", variable=self.auto_var,
            command=self._toggle_auto, bg="#141418", fg="#f4f4f6", selectcolor="#ff1e1e",
            activebackground="#141418", activeforeground="#ffffff"
        ).pack(pady=(2, 0))

        tk.Button(
            self.root, text="Mover IA ahora (si es mi turno)", bg="#ff1e1e", fg="#ffffff",
            font=("Segoe UI", 9, "bold"), relief="flat", command=lambda: self.command_queue.put("step")
        ).pack(fill="x", padx=24, pady=(4, 3))

        tk.Button(
            self.root, text="Pausa emergencia", bg="#3f3f46", fg="#ffffff",
            font=("Segoe UI", 8, "bold"), relief="flat", command=self._emergency_stop
        ).pack(fill="x", padx=24, pady=(0, 8))

        self.root.after(80, self._poll_events)
        self.root.after(80, self._animate)

    def _toggle_auto(self):
        self.command_queue.put(("auto", self.auto_var.get()))

    def _change_side(self):
        self.command_queue.put(("side", self.side_var.get()))

    def _emergency_stop(self):
        self.auto_var.set(False)
        self.side_var.set("off")
        self.command_queue.put(("emergency_stop", True))

    def _draw_mouth(self, dy):
        self.canvas.delete(self.mouth)
        if self.mood == "happy":
            self.mouth = self.canvas.create_arc(
                87, 90 + dy, 143, 128 + dy, start=180, extent=180, style="arc", outline="#ffffff", width=4
            )
        elif self.mood == "shock":
            self.mouth = self.canvas.create_oval(
                103, 102 + dy, 127, 126 + dy, fill="#0c0c0f", outline="#ffffff", width=2
            )
        elif self.mood == "sad":
            self.mouth = self.canvas.create_arc(
                90, 110 + dy, 140, 136 + dy, start=0, extent=180, style="arc", outline="#ffffff", width=3
            )
        else:
            self.mouth = self.canvas.create_line(
                97, 112 + dy, 133, 112 + dy, fill="#ffffff", width=3
            )

    def _animate(self):
        self.tick += 1
        bob = int(round(4 * (1 if (self.tick // 6) % 2 == 0 else -1))) if self.mood in ("happy", "shock") else int(round(2 * (1 if (self.tick // 10) % 2 == 0 else -1)))
        tilt = -4 if self.mood == "thinking" and (self.tick // 12) % 2 == 0 else 0

        self.canvas.coords(self.body, 40 + tilt, 16 + bob, 190 + tilt, 166 + bob)
        self.canvas.coords(self.eye_l, 69 + tilt, 52 + bob, 107 + tilt, 96 + bob)
        self.canvas.coords(self.eye_r, 123 + tilt, 52 + bob, 161 + tilt, 96 + bob)
        self.canvas.coords(self.heart_l, 85 + tilt, 70 + bob)
        self.canvas.coords(self.heart_r, 139 + tilt, 70 + bob)
        self.canvas.coords(self.chest, 115 + tilt, 143 + bob)
        self._draw_mouth(bob)
        self.root.after(90, self._animate)

    def apply_event(self, payload):
        mood = payload.get("mood", "thinking")
        text = payload.get("text", "")
        thought = payload.get("thought", "")
        games = payload.get("games")
        states = payload.get("states")
        side = payload.get("side")

        self.mood = mood
        self.status_lbl.config(text=text)
        if thought:
            self.thought_lbl.config(text=f"Pensamiento: {thought}")
        if games is not None and states is not None:
            side_txt = side or self.side_var.get()
            self.meta_lbl.config(text=f"Partidas: {games} | Estados: {states} | Lado: {side_txt}")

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


def read_lichess_board_state(page):
    """Lee orientación, estado de partida, turno en UI, piezas y jugadas SAN de Lichess."""
    js = """
    () => {
      const wrap = document.querySelector('.cg-wrap');
      const boardEl = document.querySelector('cg-board');
      const orientation = wrap && wrap.classList.contains('orientation-black') ? 'black' : 'white';
      const bodyText = (document.body.innerText || '');
      const waitingOpponent = /esperando al oponente|waiting for opponent/i.test(bodyText);
      const gameOver = /jaque mate|checkmate|tablas|draw|abandono|resigned|tiempo agotado|time out|partida terminada/i.test(bodyText);
      const canUndo = !!document.querySelector('.takeback');
      const myTurnText = /tu turno|your turn/i.test(bodyText);

      let detectedColor = 'unknown';
      if (/juegas con blancas|playing as white/i.test(bodyText)) detectedColor = 'white';
      else if (/juegas con negras|playing as black/i.test(bodyText)) detectedColor = 'black';

      const moveNodes = document.querySelectorAll('l4x kwdb, kwdb, .moves move, .t-view move');
      let moves = Array.from(moveNodes).map(n => n.textContent.trim()).filter(Boolean);
      if (!moves.length) {
        moves = Array.from(document.querySelectorAll('.moves *'))
          .filter(el => el.tagName.toLowerCase() === 'move')
          .map(el => el.textContent.trim())
          .filter(Boolean);
      }

      const pieces = [];
      if (boardEl) {
        const box = boardEl.getBoundingClientRect();
        const sqW = box.width / 8;
        const sqH = box.height / 8;
        document.querySelectorAll('cg-board piece').forEach(p => {
          const r = p.getBoundingClientRect();
          const cx = (r.left + r.right) / 2 - box.left;
          const cy = (r.top + r.bottom) / 2 - box.top;
          let col = Math.floor(cx / sqW);
          let row = Math.floor(cy / sqH);
          col = Math.max(0, Math.min(7, col));
          row = Math.max(0, Math.min(7, row));
          const file = orientation === 'white' ? 'abcdefgh'[col] : 'hgfedcba'[col];
          const rank = orientation === 'white' ? String(8 - row) : String(row + 1);
          const cls = p.className || '';
          const color = cls.includes('white') ? 'w' : (cls.includes('black') ? 'b' : '');
          const roleMap = { pawn: 'p', knight: 'n', bishop: 'b', rook: 'r', queen: 'q', king: 'k' };
          let role = '';
          for (const k of Object.keys(roleMap)) {
            if (cls.includes(k)) { role = roleMap[k]; break; }
          }
          if (color && role) {
            pieces.push({ sq: file + rank, sym: color === 'w' ? role.toUpperCase() : role });
          }
        });
      }

      const promoVisible = !!document.querySelector('#promotion-choice, .promotion-choice');

      return {
        hasBoard: !!boardEl,
        orientation,
        waitingOpponent,
        gameOver,
        myTurnText,
        detectedColor,
        moves,
        pieces,
        promoVisible,
        url: location.href
      };
    }
    """
    try:
        return page.evaluate(js) or {}
    except Exception:
        return {}


def build_board_from_state(state):
    """Intenta reconstruir un chess.Board desde SAN; si falla, valida contra piezas visibles."""
    board = chess.Board()
    san_moves = state.get("moves") or []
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

    if sync_ok:
        return board, valid_history, True

    # Fallback: reconstruir tablero desde piezas visibles en cg-board
    dom_pieces = state.get("pieces") or []
    if len(dom_pieces) >= 2:
        fb = chess.Board(None)
        for item in dom_pieces:
            try:
                sq = chess.parse_square(item["sq"])
                fb.set_piece_at(sq, chess.Piece.from_symbol(item["sym"]))
            except Exception:
                pass
        if fb.king(chess.WHITE) and fb.king(chess.BLACK):
            fb.turn = chess.WHITE if state.get("myTurnText") else chess.BLACK
            return fb, [], False

    return chess.Board(), [], False


def square_to_coords(page, sq_name, orientation="white"):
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
    """Explica una jugada usando la evaluación actual del motor Minimax."""
    state = get_board_key(board)
    san = board.san(move)
    learned = float(brain["qTable"].get(state, {}).get(san, 0.0))
    perspective = board.turn
    before = evaluate_position(board, perspective)
    reasons = []

    is_capture = board.is_capture(move)
    is_promotion = move.promotion is not None
    board.push(move)
    after = evaluate_position(board, perspective)
    if board.is_checkmate():
        reasons.append("¡mate!")
    elif is_capture:
        reasons.append("captura")
    if is_promotion:
        reasons.append("promoción")
    if board.is_check() and not board.is_checkmate():
        reasons.append("jaque")
    board.pop()

    heur = after - before
    if not reasons:
        reasons.append("desarrollo/control")
    return f"{san} ({', '.join(reasons)} | Q={learned:+.2f}, H={heur:+.2f})"


def handle_promotion_if_needed(page, move):
    if not move.promotion:
        return
    time.sleep(0.15)
    role_map = {
        chess.QUEEN: "queen",
        chess.ROOK: "rook",
        chess.BISHOP: "bishop",
        chess.KNIGHT: "knight",
    }
    role = role_map.get(move.promotion, "queen")
    try:
        loc = page.locator(f"#promotion-choice .{role}, .promotion-choice .{role}").first
        if loc.count() > 0:
            loc.click()
    except Exception:
        pass


def play_move_on_lichess(page, move, orientation="white"):
    uci = move.uci()
    from_sq, to_sq = uci[:2], uci[2:4]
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
    handle_promotion_if_needed(page, move)
    return True


def resolve_bot_color(side_mode, detected_color, board_turn):
    if side_mode == "off":
        return None
    if side_mode == "white":
        return chess.WHITE
    if side_mode == "black":
        return chess.BLACK
    # auto
    if detected_color == "white":
        return chess.WHITE
    if detected_color == "black":
        return chess.BLACK
    return board_turn


def lichess_worker(event_queue, command_queue):
    brain = load_brain()
    auto_play = False
    manual_step = False
    side_mode = "auto"
    history = []
    last_seen_key = None
    last_move_attempt_at = 0.0
    scored_game_key = None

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
            "thought": "Visión DOM + validación de turno activas.",
            "games": brain["games"],
            "states": len(brain["qTable"]),
            "side": side_mode,
        })

        while browser.is_connected():
            inject_visual_cursor(page)

            while not command_queue.empty():
                cmd = command_queue.get_nowait()
                if cmd == "step":
                    manual_step = True
                elif isinstance(cmd, tuple) and cmd[0] == "auto":
                    auto_play = bool(cmd[1])
                elif isinstance(cmd, tuple) and cmd[0] == "side":
                    side_mode = cmd[1]
                elif isinstance(cmd, tuple) and cmd[0] == "emergency_stop":
                    auto_play = False
                    manual_step = False
                    side_mode = "off"
                    event_queue.put({
                        "mood": "sad",
                        "text": "Pausa de emergencia activada.",
                        "thought": "Bot detenido por seguridad.",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                        "side": side_mode,
                    })

            ui_state = read_lichess_board_state(page)
            if not ui_state.get("hasBoard"):
                time.sleep(0.4)
                continue

            san_moves = ui_state.get("moves") or []
            orientation = ui_state.get("orientation", "white")
            board, valid_history, sync_ok = build_board_from_state(ui_state)
            state_key = f"{ui_state.get('url', '')}|{len(san_moves)}|{board.fen()}"

            if state_key != last_seen_key:
                last_seen_key = state_key
                if valid_history:
                    history = valid_history

                if ui_state.get("gameOver") and scored_game_key != ui_state.get("url"):
                    scored_game_key = ui_state.get("url")
                    if board.is_checkmate():
                        res = "b" if board.turn == chess.WHITE else "w"
                        brain["whiteWins" if res == "w" else "blackWins"] += 1
                        msg = "¡Jaque mate! Guardé en JSON ⭐"
                    else:
                        res = "d"
                        brain["draws"] += 1
                        msg = "Partida cerrada (abandono/tablas). Sin inflar victorias."
                    brain["games"] += 1
                    learn_from_game(brain, history, res)
                    save_brain(brain)
                    append_log(f"FIN ({res}) | url={ui_state.get('url')} | jugadas={len(history)}")
                    event_queue.put({
                        "mood": "happy" if board.is_checkmate() else "sad",
                        "text": msg,
                        "thought": f"Cerebro actualizado ({brain['games']} partidas).",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                        "side": side_mode,
                    })
                elif board.is_check():
                    event_queue.put({
                        "mood": "shock",
                        "text": "¡Jaque en el tablero! 🔥",
                        "thought": "Rey amenazado; buscando respuesta legal.",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                        "side": side_mode,
                    })
                else:
                    turno_txt = "Blancas" if board.turn == chess.WHITE else "Negras"
                    lado_txt = ui_state.get("detectedColor", "?")
                    event_queue.put({
                        "mood": "thinking",
                        "text": f"Turno: {turno_txt} | Jugadas: {len(san_moves)}",
                        "thought": f"Lado detectado: {lado_txt} | sync={'OK' if sync_ok else 'DOM'}",
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                        "side": side_mode,
                    })

            bot_color = resolve_bot_color(side_mode, ui_state.get("detectedColor", "unknown"), board.turn)
            waiting = bool(ui_state.get("waitingOpponent"))
            game_over = bool(ui_state.get("gameOver")) or board.is_game_over()
            is_my_turn = (bot_color is not None) and (board.turn == bot_color) and (not waiting) and (not game_over)

            if (auto_play or manual_step) and not is_my_turn:
                manual_step = False
                reason = "Esperando oponente" if waiting else ("Partida terminada" if game_over else "No es mi turno")
                event_queue.put({
                    "mood": "thinking",
                    "text": f"Esperando ({reason})",
                    "thought": "Bloqueo de turno activo: no muevo piezas ajenas.",
                    "games": brain["games"],
                    "states": len(brain["qTable"]),
                    "side": side_mode,
                })
                time.sleep(0.35)
                continue

            if is_my_turn and (auto_play or manual_step) and (time.time() - last_move_attempt_at > 1.1):
                manual_step = False
                legal_moves = list(board.legal_moves)
                move = choose_move(board, brain, epsilon=0.0, depth=2)
                if move and move in legal_moves:
                    thought = describe_move_thought(board, move, brain)
                    think_time = random.uniform(0.65, 1.45)
                    event_queue.put({
                        "mood": "thinking",
                        "text": f"Pensando ({think_time:.1f}s)...",
                        "thought": thought,
                        "games": brain["games"],
                        "states": len(brain["qTable"]),
                        "side": side_mode,
                    })
                    box = page.locator("cg-board").first.bounding_box()
                    if box:
                        rx = box["x"] + random.uniform(0.2, 0.8) * box["width"]
                        ry = box["y"] + random.uniform(0.2, 0.8) * box["height"]
                        move_cursor_smooth(page, rx, ry, steps=10)
                    time.sleep(think_time)

                    # Re-validar estado justo antes de mover
                    fresh_ui = read_lichess_board_state(page)
                    fresh_board, _, _ = build_board_from_state(fresh_ui)
                    fresh_color = resolve_bot_color(side_mode, fresh_ui.get("detectedColor", "unknown"), fresh_board.turn)
                    if (
                        not fresh_ui.get("waitingOpponent")
                        and not fresh_ui.get("gameOver")
                        and fresh_color == bot_color
                        and fresh_board.turn == bot_color
                        and move in fresh_board.legal_moves
                    ):
                        was_cap = fresh_board.is_capture(move)
                        san = fresh_board.san(move)
                        last_move_attempt_at = time.time()
                        if play_move_on_lichess(page, move, orientation=fresh_ui.get("orientation", orientation)):
                            append_log(f"JUGADA {san} ({move.uci()}) | {thought}")
                            mood = "happy" if was_cap else "thinking"
                            msg = f"¡Capturé con {san}!" if was_cap else f"Jugando {san}..."
                            event_queue.put({
                                "mood": mood,
                                "text": msg,
                                "thought": thought,
                                "games": brain["games"],
                                "states": len(brain["qTable"]),
                                "side": side_mode,
                            })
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
