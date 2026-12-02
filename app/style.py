from __future__ import annotations


THEMES = {
    "copper": {
        "window": "#f5efe6",
        "panel": "#fffaf3",
        "panel_alt": "#e8ddd0",
        "surface": "#fffdf9",
        "surface_alt": "#f0e5d7",
        "text": "#2f241c",
        "muted": "#7a6659",
        "accent": "#b75e2b",
        "accent_soft": "#d9864a",
        "border": "#d8c0ab",
        "shadow": "#d5b89f",
        "selected": "#f2cfad",
    },
    "fjord": {
        "window": "#e9f0f2",
        "panel": "#f7fbfc",
        "panel_alt": "#d5e3e8",
        "surface": "#ffffff",
        "surface_alt": "#edf4f7",
        "text": "#1f3138",
        "muted": "#5b727b",
        "accent": "#1d6f8a",
        "accent_soft": "#4e95a7",
        "border": "#b9cbd2",
        "shadow": "#bdd0d7",
        "selected": "#cbe5ef",
    },
    "moss": {
        "window": "#eef1e3",
        "panel": "#fbfcf7",
        "panel_alt": "#dde4ce",
        "surface": "#ffffff",
        "surface_alt": "#f1f5e7",
        "text": "#25301e",
        "muted": "#66725c",
        "accent": "#5b7f37",
        "accent_soft": "#85a85f",
        "border": "#cad5bc",
        "shadow": "#ced9bf",
        "selected": "#dbe8c7",
    },
}


def available_themes() -> list[str]:
    return list(THEMES.keys())


def build_stylesheet(theme_name: str) -> str:
    theme = THEMES.get(theme_name, THEMES["copper"])
    return f"""
    QWidget {{
        background: {theme["window"]};
        color: {theme["text"]};
        font-family: "Segoe UI", "Trebuchet MS", sans-serif;
        font-size: 13px;
    }}
    QMainWindow {{
        background: {theme["window"]};
    }}
    QFrame#heroPanel, QFrame#detailPanel, QFrame#toolbarPanel, QFrame#pluginHostFrame {{
        background: {theme["panel"]};
        border: 1px solid {theme["border"]};
        border-radius: 18px;
    }}
    QFrame#heroPanel {{
        background: {theme["panel_alt"]};
    }}
    QLabel#eyebrow {{
        color: {theme["muted"]};
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1px;
        text-transform: uppercase;
    }}
    QLabel#heroTitle {{
        font-size: 28px;
        font-weight: 700;
    }}
    QLabel#heroSubtitle, QLabel#mutedText {{
        color: {theme["muted"]};
    }}
    QLineEdit, QTextEdit, QSpinBox, QComboBox, QListWidget, QTabWidget::pane, QCheckBox {{
        background: {theme["surface"]};
        border: 1px solid {theme["border"]};
        border-radius: 12px;
        padding: 8px 10px;
    }}
    QTextEdit {{
        padding: 10px;
    }}
    QListWidget {{
        outline: none;
        padding: 8px;
    }}
    QListWidget::item {{
        background: {theme["surface"]};
        border: 1px solid transparent;
        border-radius: 12px;
        padding: 10px;
        margin: 4px;
    }}
    QListWidget::item:selected {{
        background: {theme["selected"]};
        border: 1px solid {theme["accent"]};
        color: {theme["text"]};
    }}
    QListWidget#galleryList::item {{
        min-height: 84px;
        min-width: 180px;
    }}
    QPushButton {{
        background: {theme["surface_alt"]};
        border: 1px solid {theme["border"]};
        border-radius: 12px;
        padding: 9px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {theme["accent"]};
    }}
    QPushButton:disabled {{
        color: {theme["muted"]};
        background: {theme["panel_alt"]};
    }}
    QPushButton#primaryButton {{
        background: {theme["accent"]};
        color: white;
        border-color: {theme["accent"]};
    }}
    QPushButton#primaryButton:hover {{
        background: {theme["accent_soft"]};
    }}
    QTabBar::tab {{
        background: {theme["panel"]};
        border: 1px solid {theme["border"]};
        border-bottom: none;
        border-top-left-radius: 12px;
        border-top-right-radius: 12px;
        padding: 8px 14px;
        margin-right: 4px;
    }}
    QTabBar::tab:selected {{
        background: {theme["surface"]};
        color: {theme["accent"]};
    }}
    QSplitter::handle {{
        background: {theme["panel_alt"]};
        width: 8px;
    }}
    QMenuBar {{
        background: {theme["panel"]};
        color: {theme["text"]};
        border-bottom: 1px solid {theme["border"]};
        padding: 4px 8px;
        font-weight: 600;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 6px 12px;
        border-radius: 6px;
    }}
    QMenuBar::item:selected {{
        background: {theme["surface_alt"]};
        color: {theme["accent"]};
    }}
    QMenu {{
        background: {theme["surface"]};
        color: {theme["text"]};
        border: 1px solid {theme["border"]};
        border-radius: 8px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 6px 24px 6px 14px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {theme["selected"]};
        color: {theme["text"]};
    }}
    QMenu::separator {{
        height: 1px;
        background: {theme["border"]};
        margin: 4px 8px;
    }}
    """

