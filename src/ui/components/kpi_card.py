from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel
from PySide6.QtCore import Qt
from src.ui.theme import COLORS


class KPICard(QFrame):
    def __init__(self, title: str, value: str = "0", subtitle: str = "", accent_color: str = COLORS["primary"], parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setStyleSheet(f"""
            QFrame#card {{
                background-color: {COLORS['bg_card']};
                border: 1px solid {COLORS['border']};
                border-left: 4px solid {accent_color};
                border-radius: 8px;
                padding: 10px;
            }}
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        
        self.lbl_title = QLabel(title.upper())
        self.lbl_title.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px; font-weight: 700; letter-spacing: 0.5px;")
        
        self.lbl_value = QLabel(str(value))
        self.lbl_value.setStyleSheet(f"color: {COLORS['text_primary']}; font-size: 22px; font-weight: 700;")
        
        self.lbl_sub = QLabel(subtitle or "")
        self.lbl_sub.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        
        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_value)
        layout.addWidget(self.lbl_sub)
        if not subtitle:
            self.lbl_sub.hide()
        layout.addStretch()

    def update_value(self, val: str | int | float, subtitle: str | None = None):
        self.lbl_value.setText(str(val))
        if subtitle is not None:
            self.lbl_sub.setText(str(subtitle))
            self.lbl_sub.show()

    def set_value(self, value: str | int | float, subtitle: str | None = None):
        """Retrocompatibilidade com chamadas set_value em telas novas ou existentes."""
        self.update_value(value, subtitle=subtitle)

