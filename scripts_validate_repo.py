import ast
import json
import os
import sys

REQUIRED_FILES = [
    "README.md",
    "LICENSE",
    "index.html",
    "bot_chess.py",
]

REQUIRED_HTML_TOKENS = [
    "chessBotBrain_v3",
    "btnToggle",
    "btn1k",
    "btnPlayHuman",
    "btnExport",
    "fileImport",
    "engineDepth",
    "function minimax(",
    "function evaluatePosition(",
]

def check_files():
    missing = [p for p in REQUIRED_FILES if not os.path.exists(p)]
    if missing:
        print(f"ERROR: faltan archivos requeridos: {', '.join(missing)}")
        return False
    print("OK: archivos requeridos presentes.")
    return True

def check_python_syntax():
    try:
        with open("bot_chess.py", "r", encoding="utf-8") as f:
            src = f.read()
        ast.parse(src, filename="bot_chess.py")
        print("OK: sintaxis de bot_chess.py valida.")
        return True
    except SyntaxError as exc:
        print(f"ERROR: sintaxis invalida en bot_chess.py: {exc}")
        return False

def check_html():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    missing_tokens = [t for t in REQUIRED_HTML_TOKENS if t not in html]
    if missing_tokens:
        print(f"ERROR: faltan tokens en index.html: {', '.join(missing_tokens)}")
        return False
    print("OK: estructura de index.html valida.")
    return True

def check_brain_json():
    path = "cerebro_ajedrez.json"
    if not os.path.exists(path):
        print("INFO: cerebro_ajedrez.json no existe aun (opcional).")
        return True
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "qTable" not in data or not isinstance(data["qTable"], dict):
            print("ERROR: cerebro_ajedrez.json no tiene estructura valida (qTable).")
            return False
        games = int(data.get("games", 0))
        states = len(data["qTable"])
        print(f"OK: cerebro_ajedrez.json valido (partidas={games}, estados={states}).")
        return True
    except Exception as exc:
        print(f"ERROR: no se pudo leer cerebro_ajedrez.json: {exc}")
        return False

def main():
    checks = [
        check_files(),
        check_python_syntax(),
        check_html(),
        check_brain_json(),
    ]
    if not all(checks):
        sys.exit(1)
    print("VALIDACION COMPLETA: todo listo.")

if __name__ == "__main__":
    main()
