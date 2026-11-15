import io
import base64
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QMessageBox, QApplication
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QImage

from src.sync.local_api_server import get_local_ip, generate_qr_code_base64, is_server_running
from src.ui.theme import COLORS


class MobileSyncDialog(QDialog):
    """
    Dialog displaying the local Wi-Fi synchronization info and QR Code
    for instant pairing with the Android Mobile App.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sincronização Mobile — Rede Local (Wi-Fi)")
        self.setFixedSize(540, 600)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header Title
        title_lbl = QLabel("📱 CONEXÃO MOBILE ANDROID (REDE WI-FI)")
        title_lbl.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 800; letter-spacing: 0.5px;")
        layout.addWidget(title_lbl)

        sub_lbl = QLabel(
            "Conecte o smartphone da sua equipe ao mesmo Wi-Fi deste computador para sincronizar "
            "agendas, fichas de clientes, atendimentos e fotos em tempo real."
        )
        sub_lbl.setWordWrap(True)
        sub_lbl.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
        layout.addWidget(sub_lbl)

        # Status & IP Card
        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet(f"""
            QFrame#card {{
                background-color: {COLORS['bg_card']};
                border: 1px solid {COLORS['border']};
                border-radius: 10px;
                padding: 14px;
            }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(8)

        from src.sync.local_api_server import get_server_info
        info = get_server_info()
        self.server_url = info.get("server_url", f"http://{get_local_ip()}:8090")
        running = info.get("is_active", False)
        status_text = "🟢 SERVIDOR ATIVO NA REDE LOCAL" if running else "🟡 SERVIDOR INICIALIZANDO..."
        status_color = COLORS['success'] if running else COLORS['warning']

        lbl_status = QLabel(status_text)
        lbl_status.setStyleSheet(f"color: {status_color}; font-weight: 800; font-size: 13px;")
        c_layout.addWidget(lbl_status)

        lbl_ip_info = QLabel(f"Endereço IP Local do PC:  <b style='color: {COLORS['accent_cyan']}; font-size: 14px;'>{self.server_url}</b>")
        lbl_ip_info.setTextFormat(Qt.RichText)
        c_layout.addWidget(lbl_ip_info)

        lbl_port_info = QLabel(f"Porta de Comunicação:  <b>{info.get('port', 8090)} (HTTP LAN)</b>")
        lbl_port_info.setTextFormat(Qt.RichText)
        c_layout.addWidget(lbl_port_info)

        layout.addWidget(card)

        # QR Code Section
        qr_frame = QFrame()
        qr_frame.setStyleSheet(f"""
            background-color: #1e222d;
            border: 1px solid {COLORS['border']};
            border-radius: 10px;
            padding: 12px;
        """)
        qr_layout = QVBoxLayout(qr_frame)
        qr_layout.setAlignment(Qt.AlignCenter)
        qr_layout.setSpacing(10)

        lbl_qr_title = QLabel("ESCANEIE COM O APLICATIVO MOBILE:")
        lbl_qr_title.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px; font-weight: 700;")
        qr_layout.addWidget(lbl_qr_title, alignment=Qt.AlignCenter)

        self.lbl_qr_img = QLabel()
        self.lbl_qr_img.setFixedSize(200, 200)
        self.lbl_qr_img.setStyleSheet("background-color: white; border-radius: 8px; padding: 6px;")
        self.lbl_qr_img.setAlignment(Qt.AlignCenter)
        
        # Render QR Code
        qr_b64 = generate_qr_code_base64(self.server_url)
        if qr_b64:
            img_bytes = base64.b64decode(qr_b64)
            qimg = QImage.fromData(img_bytes)
            pixmap = QPixmap.fromImage(qimg).scaled(190, 190, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_qr_img.setPixmap(pixmap)
        else:
            self.lbl_qr_img.setText("QR Code Indisponível")

        qr_layout.addWidget(self.lbl_qr_img, alignment=Qt.AlignCenter)
        layout.addWidget(qr_frame)

        # Bottom Buttons
        btn_pair = QPushButton("➕ Vincular Novo Smartphone (PIN 5 min)")
        btn_pair.setObjectName("primary")
        btn_pair.clicked.connect(self._open_pin_pairing)
        layout.addWidget(btn_pair)

        btn_layout = QHBoxLayout()
        btn_copy = QPushButton("📋 Copiar Endereço IP")
        btn_copy.clicked.connect(self._copy_ip)
        btn_layout.addWidget(btn_copy)

        btn_close = QPushButton("Fechar")
        btn_close.clicked.connect(self.close)
        btn_layout.addWidget(btn_close)

        layout.addLayout(btn_layout)

    def _open_pin_pairing(self):
        from src.ui.dialogs.device_pairing_dialog import DevicePairingDialog
        dlg = DevicePairingDialog(self)
        dlg.exec()

    def _copy_ip(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.server_url)
        QMessageBox.information(
            self,
            "Copiado",
            f"Endereço copiado para a área de transferência:\n{self.server_url}"
        )

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()

