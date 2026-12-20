# chess-ai

Entorno sandbox de ajedrez con autoaprendizaje (**self-play**) en el navegador y sincronizacion con **Python** mediante `cerebro_ajedrez.json`.

## Caracteristicas
- **Web Sandbox (`index.html`)**: auto-juego visual, simulacion rapida de 1,000 partidas, modo jugar contra el bot, guardado en `localStorage` y fusion de cerebros.
- **Entrenador Python (`bot_chess.py`)**: entrenamiento por lotes con `python-chess`, guardado atomico y evaluacion heuristica de respaldo.
- **Validador (`scripts/validate_repo.py`)**: revisa sintaxis de Python, estructura de `index.html`, existencia de archivos clave y validez de `cerebro_ajedrez.json` (si existe).
- **CI/CD con GitHub Actions (`.github/workflows/chess-ci.yml`)**: valida el repo, ejecuta pruebas de humo del bot y publica automaticamente en **GitHub Pages**.

## Uso rapido
1. Abre `index.html` o entra a tu enlace de **GitHub Pages** (`https://anyelo888ra-ux.github.io/chess-ai/`).
2. Entrena en la web y descarga `cerebro_ajedrez.json`.
3. Colocalo junto a `bot_chess.py` y ejecuta:
   ```bash
   pip install chess
   python bot_chess.py
   ```
4. Vuelve a fusionar el archivo en la web.

## Juego limpio
Este proyecto es para entrenamiento local/sandbox y entornos abiertos permitidos. No uses automatizacion en partidas contra humanos en plataformas con politicas antitrampas estrictas.

## Licencia
MIT — ver `LICENSE`.
