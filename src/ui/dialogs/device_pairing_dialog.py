import io
import base64
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QMessageBox, QApplication
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QImage, QFont

from src.sync.local_api_server import pin_manager, get_local_ip
from src.ui.theme import COLORS


class DevicePairingDialog(QDialog):
    """
    Pairing Modal Dialog:
    - Generates 6-digit numeric PIN with 5-minute expiration
    - Displays large QR Code
    - Displays active countdown timer (05:00)
    - Automatically updates when time expires
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Vincular Novo Smartphone — Studio Manager Mobile")
        self.setFixedSize(540, 680)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.remaining_seconds = 300
        self.pin_data = None

        self._init_ui()
        self._generate_new_pin()

        # 1-second countdown timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start(1000)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        # Header
        title = QLabel("📱 VINCULAR NOVO DISPOSITIVO MOBILE")
        title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 800;")
        layout.addWidget(title)

        desc = QLabel(
            "Abra o app <b>StudioManagerMobile.apk</b> no smartphone do funcionário conectado "
            "ao mesmo Wi-Fi deste estúdio e aponte a câmera para o QR Code abaixo ou digite o PIN de 6 dígitos."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        layout.addWidget(desc)

        # QR Code Display Frame
        qr_frame = QFrame()
        qr_frame.setStyleSheet(f"""
            background-color: #1a1e29;
            border: 1px solid {COLORS['border']};
            border-radius: 12px;
            padding: 12px;
        """)
        qr_layout = QVBoxLayout(qr_frame)
        qr_layout.setAlignment(Qt.AlignCenter)
        qr_layout.setSpacing(10)

        self.lbl_qr = QLabel()
        self.lbl_qr.setFixedSize(220, 220)
        self.lbl_qr.setStyleSheet("background-color: white; border-radius: 8px; padding: 6px;")
        self.lbl_qr.setAlignment(Qt.AlignCenter)
        qr_layout.addWidget(self.lbl_qr, alignment=Qt.AlignCenter)

        layout.addWidget(qr_frame)

        # PIN & Timer Card
        card_pin = QFrame()
        card_pin.setStyleSheet(f"""
            background-color: {COLORS['bg_card']};
            border: 1px solid {COLORS['border']};
            border-radius: 10px;
            padding: 12px;
        """)
        c_layout = QVBoxLayout(card_pin)
        c_layout.setAlignment(Qt.AlignCenter)
        c_layout.setSpacing(6)

        lbl_pin_title = QLabel("CÓDIGO PIN DE VÍNCULO (USO ÚNICO):")
        lbl_pin_title.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px; font-weight: 700; letter-spacing: 1px;")
        c_layout.addWidget(lbl_pin_title, alignment=Qt.AlignCenter)

        self.lbl_pin = QLabel("------")
        self.lbl_pin.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-size: 32px; font-weight: 900; letter-spacing: 6px;")
        self.lbl_pin.setAlignment(Qt.AlignCenter)
        c_layout.addWidget(self.lbl_pin, alignment=Qt.AlignCenter)

        # Countdown Timer
        self.lbl_timer = QLabel("⏱️ Válido por: 05:00")
        self.lbl_timer.setStyleSheet(f"color: {COLORS['accent_gold']}; font-size: 13px; font-weight: 700;")
        self.lbl_timer.setAlignment(Qt.AlignCenter)
        c_layout.addWidget(self.lbl_timer, alignment=Qt.AlignCenter)

        layout.addWidget(card_pin)

        # Buttons
        b_layout = QHBoxLayout()
        btn_regen = QPushButton("🔄 Gerar Novo PIN")
        btn_regen.clicked.connect(self._generate_new_pin)
        b_layout.addWidget(btn_regen)

        btn_copy = QPushButton("📋 Copiar PIN")
        btn_copy.clicked.connect(self._copy_pin)
        b_layout.addWidget(btn_copy)

        btn_close = QPushButton("Concluir")
        btn_close.clicked.connect(self.close)
        b_layout.addWidget(btn_close)

        layout.addLayout(b_layout)

    def _generate_new_pin(self):
        self.pin_data = pin_manager.generate_pin()
        pin = self.pin_data["pin"]
        self.lbl_pin.setText(f"{pin[:3]} {pin[3:]}")
        self.remaining_seconds = 300
        self.lbl_timer.setText("⏱️ Válido por: 05:00")
        self.lbl_timer.setStyleSheet(f"color: {COLORS['accent_gold']}; font-size: 13px; font-weight: 700;")

        # Render QR Code
        qr_b64 = self.pin_data.get("qr_code_base64")
        if qr_b64:
            img_bytes = base64.b64decode(qr_b64)
            qimg = QImage.fromData(img_bytes)
            pixmap = QPixmap.fromImage(qimg).scaled(210, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_qr.setPixmap(pixmap)

    def _on_tick(self):
        if self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            mins = self.remaining_seconds // 60
            secs = self.remaining_seconds % 60
            self.lbl_timer.setText(f"⏱️ Válido por: {mins:02d}:{secs:02d}")
            if self.remaining_seconds < 60:
                self.lbl_timer.setStyleSheet(f"color: {COLORS['danger']}; font-size: 13px; font-weight: 800;")
        else:
            self.lbl_timer.setText("⚠️ PIN EXPIRADO — Gere um novo PIN")
            self.lbl_timer.setStyleSheet(f"color: {COLORS['danger']}; font-size: 13px; font-weight: 800;")

    def _copy_pin(self):
        if self.pin_data:
            QApplication.clipboard().setText(self.pin_data["pin"])
            QMessageBox.information(self, "Copiado", f"Código PIN {self.pin_data['pin']} copiado!")

    def reject(self):
        self.close()

    def closeEvent(self, event):
        if hasattr(self, "timer") and self.timer:
            try:
                self.timer.stop()
            except Exception:
                pass
        event.accept()
        super().reject()

