# chess-ai

Entorno sandbox de ajedrez con autoaprendizaje (**self-play**) en el navegador y sincronizacion con **Python** mediante `cerebro_ajedrez.json`.

## Caracteristicas
- **Web Sandbox (`index.html`)**: auto-juego visual, simulacion rapida de 1,000 partidas, modo jugar contra el bot, guardado en `localStorage` y fusion de cerebros. El rival del modo local usa busqueda Minimax con poda Alpha-Beta, evaluacion de material/posicion y selector de profundidad (1–3 plies).
- **Entrenador Python (`bot_chess.py`)**: entrenamiento por lotes con `python-chess`, guardado atomico y motor Minimax con poda Alpha-Beta (profundidad limitada), evaluación de material/posición y ordenamiento de jugadas.
- **Validador (`scripts_validate_repo.py`)**: revisa sintaxis de Python, estructura de `index.html`, existencia de archivos clave y validez de `cerebro_ajedrez.json` (si existe).
- **CI/CD con GitHub Actions (`.github/workflows/chess-ci.yml`)**: valida el repo, ejecuta pruebas de humo del bot y publica automaticamente en **GitHub Pages**.

## Uso rapido
1. Abre `index.html` o entra a tu enlace de **GitHub Pages** (`https://anyelo888ra-ux.github.io/chess-ai/`).
2. Entrena en la web y descarga `cerebro_ajedrez.json`.
3. Colocalo junto a `bot_chess.py` y ejecuta:
   ```bash
   pip install chess
   python bot_chess.py
   ```
4. Vuelve a fusionar el archivo en la web. La web valida el formato y conserva el esquema del cerebro v3 al cargar datos antiguos.

## Juego limpio
Este proyecto es para entrenamiento local/sandbox y entornos abiertos permitidos. El motor mejorado esta pensado para el sandbox y partidas locales. No automatices partidas clasificatorias ni uses asistencia de motor donde la plataforma no lo permita.

## Licencia
MIT — ver `LICENSE`.
