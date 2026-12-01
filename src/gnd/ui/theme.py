"""Tema visual compartido de la UI de GND (tkinter dark mode).

Paleta moderna (inspirada en GitHub/VS Code dark) con alto contraste y
acento azul. Centraliza colores y helpers de estilo para que main_window,
sections, charts, warp y speed compartan la misma identidad visual.

Estos valores NO afectan lógica ni tests: solo estética.
"""

from __future__ import annotations

# --- Paleta base ---
BG = "#0d1117"  # fondo principal
BG_ALT = "#161b22"  # superficies secundarias (top bar, frames)
BG_ELEV = "#21262d"  # elementos elevados (botones, inputs)
BG_HOVER = "#30363d"  # hover
FG = "#e6edf3"  # texto principal
FG_DIM = "#8b949e"  # texto secundario
FG_MUTED = "#6e7681"  # texto terciario / placeholders
ACCENT = "#2f81f7"  # acento primario (azul)
ACCENT_HOVER = "#58a6ff"  # acento hover
SUCCESS = "#3fb950"  # verde (OK, improved)
WARNING = "#d29922"  # amarillo (caution)
DANGER = "#f85149"  # rojo (error, degraded)
BORDER = "#30363d"  # bordes sutiles

# --- Fuentes ---
FONT_UI = "Segoe UI"
FONT_MONO = "Consolas"

# --- Helpers de color por veredicto ---
VERDICT_COLORS = {
    "safe_to_play": SUCCESS,
    "playable": WARNING,
    "not_recommended_ranked": "#db6d28",
    "serious_issue": DANGER,
}

# --- Colores de estado de comparación ---
STATUS_COLORS = {
    "improved": SUCCESS,
    "degraded": DANGER,
    "neutral": WARNING,
    "unavailable": DANGER,
    "state_timeout": "#ce9178",
    "error": DANGER,
    "ok": SUCCESS,
}
