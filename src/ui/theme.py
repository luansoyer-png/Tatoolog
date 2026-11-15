"""Modern Commercial Dark Theme for Tatoolog."""

COLORS = {
    "bg_main": "#0d0e12",
    "bg_surface": "#16171f",
    "bg_secondary": "#16171f",
    "bg_card": "#1d1f2b",
    "card": "#1d1f2b",
    "bg_input": "#252737",
    "bg_hover": "#2d3043",
    "border": "#2f3349",
    "border_focus": "#8b5cf6",
    
    "primary": "#8b5cf6",
    "primary_hover": "#9f75ff",
    "primary_pressed": "#7c3aed",
    
    "accent_cyan": "#06b6d4",
    "accent_gold": "#eab308",
    "success": "#10b981",
    "warning": "#f59e0b",
    "danger": "#ef4444",
    
    "text_primary": "#f8fafc",
    "text_secondary": "#94a3b8",
    "text_muted": "#64748b",
}

DARK_STYLESHEET = f"""
QMainWindow, QDialog, QWidget {{
    background-color: {COLORS["bg_main"]};
    color: {COLORS["text_primary"]};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    font-size: 13px;
}}

QWidget#sidebar {{
    background-color: {COLORS["bg_surface"]};
    border-right: 1px solid {COLORS["border"]};
}}

QWidget#topbar {{
    background-color: {COLORS["bg_surface"]};
    border-bottom: 1px solid {COLORS["border"]};
}}

QFrame#card {{
    background-color: {COLORS["bg_card"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 8px;
}}

QLabel {{
    color: {COLORS["text_primary"]};
}}

QLabel#muted {{
    color: {COLORS["text_secondary"]};
    font-size: 12px;
}}

QLabel#h1 {{
    font-size: 20px;
    font-weight: 700;
    color: {COLORS["text_primary"]};
}}

QLabel#h2 {{
    font-size: 16px;
    font-weight: 600;
    color: {COLORS["text_primary"]};
}}

QLabel#h3 {{
    font-size: 14px;
    font-weight: 600;
    color: {COLORS["text_secondary"]};
}}

/* Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QComboBox {{
    background-color: {COLORS["bg_input"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    padding: 7px 10px;
    selection-background-color: {COLORS["primary"]};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTimeEdit:focus, QComboBox:focus {{
    border: 1px solid {COLORS["primary"]};
    background-color: {COLORS["bg_hover"]};
}}

QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled {{
    background-color: #1a1b24;
    color: {COLORS["text_muted"]};
    border: 1px solid #232533;
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {COLORS["bg_card"]};
    border: 1px solid {COLORS["border"]};
    selection-background-color: {COLORS["primary"]};
    selection-color: #ffffff;
    padding: 4px;
    outline: none;
}}

/* Buttons */
QPushButton {{
    background-color: {COLORS["bg_card"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {COLORS["bg_hover"]};
    border-color: {COLORS["border_focus"]};
}}

QPushButton:pressed {{
    background-color: {COLORS["bg_surface"]};
}}

QPushButton:disabled {{
    background-color: #1a1b24;
    color: {COLORS["text_muted"]};
    border-color: #232533;
}}

QPushButton#primary {{
    background-color: {COLORS["primary"]};
    color: #ffffff;
    border: 1px solid {COLORS["primary"]};
}}

QPushButton#primary:hover {{
    background-color: {COLORS["primary_hover"]};
    border-color: {COLORS["primary_hover"]};
}}

QPushButton#primary:pressed {{
    background-color: {COLORS["primary_pressed"]};
}}

QPushButton#danger {{
    background-color: #7f1d1d;
    color: #fecaca;
    border: 1px solid #991b1b;
}}

QPushButton#danger:hover {{
    background-color: {COLORS["danger"]};
    color: #ffffff;
}}

QPushButton#success {{
    background-color: #064e3b;
    color: #a7f3d0;
    border: 1px solid #059669;
}}

QPushButton#success:hover {{
    background-color: {COLORS["success"]};
    color: #ffffff;
}}

/* Sidebar navigation buttons */
QPushButton#nav_button {{
    background-color: transparent;
    color: {COLORS["text_secondary"]};
    border: none;
    border-radius: 6px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton#nav_button:hover {{
    background-color: {COLORS["bg_hover"]};
    color: {COLORS["text_primary"]};
}}

QPushButton#nav_button[active="true"] {{
    background-color: rgba(139, 92, 246, 0.18);
    color: {COLORS["primary_hover"]};
    font-weight: 600;
    border-left: 3px solid {COLORS["primary"]};
}}

/* Tables */
QTableWidget, QTableView {{
    background-color: {COLORS["bg_card"]};
    alternate-background-color: #191b26;
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    gridline-color: #282b3d;
    selection-background-color: rgba(139, 92, 246, 0.35);
    selection-color: #ffffff;
}}

QHeaderView::section {{
    background-color: {COLORS["bg_surface"]};
    color: {COLORS["text_secondary"]};
    padding: 8px 10px;
    border: none;
    border-bottom: 2px solid {COLORS["border"]};
    font-weight: 600;
    text-transform: uppercase;
    font-size: 11px;
}}

QTableCornerButton::section {{
    background-color: {COLORS["bg_surface"]};
    border: none;
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: {COLORS["bg_surface"]};
    width: 8px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: {COLORS["border"]};
    min-height: 24px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {COLORS["primary"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: {COLORS["bg_surface"]};
    height: 8px;
    margin: 0;
}}

QScrollBar::handle:horizontal {{
    background: {COLORS["border"]};
    min-width: 24px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {COLORS["primary"]};
}}

/* Tabs */
QTabWidget::pane {{
    border: 1px solid {COLORS["border"]};
    background-color: {COLORS["bg_card"]};
    border-radius: 6px;
}}

QTabBar::tab {{
    background-color: {COLORS["bg_surface"]};
    color: {COLORS["text_secondary"]};
    padding: 8px 16px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    background-color: {COLORS["bg_card"]};
    color: {COLORS["primary_hover"]};
    font-weight: 600;
    border-bottom: 2px solid {COLORS["primary"]};
}}

QTabBar::tab:hover:!selected {{
    background-color: {COLORS["bg_hover"]};
    color: {COLORS["text_primary"]};
}}

/* Group Box */
QGroupBox {{
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
    color: {COLORS["text_secondary"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 4px;
    color: {COLORS["text_primary"]};
}}

/* Checkbox & Radio */
QCheckBox, QRadioButton {{
    color: {COLORS["text_primary"]};
    spacing: 8px;
}}

QCheckBox::indicator, QRadioButton::indicator {{
    width: 18px;
    height: 18px;
    border: 1px solid {COLORS["border"]};
    border-radius: 4px;
    background-color: {COLORS["bg_input"]};
}}

QRadioButton::indicator {{
    border-radius: 9px;
}}

QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {COLORS["primary"]};
    border-color: {COLORS["primary"]};
}}

/* Status and Alerts */
QStatusBar {{
    background-color: {COLORS["bg_surface"]};
    color: {COLORS["text_secondary"]};
    border-top: 1px solid {COLORS["border"]};
}}

QToolTip {{
    background-color: {COLORS["bg_card"]};
    color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["border"]};
    padding: 5px;
    border-radius: 4px;
}}
"""

