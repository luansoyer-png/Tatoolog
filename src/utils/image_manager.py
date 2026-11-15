import os
import shutil
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, QMessageBox
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QFont, QPainterPath
from PySide6.QtCore import Qt, QSize
from src.config import STORAGE_CLIENTS, STORAGE_JEWELRY

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def validate_image_file(file_path: str) -> Tuple[bool, str]:
    """
    Validate that file exists, has allowed extension, and is a valid decodable image.
    Prevents execution of disguised malicious files.
    """
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        return False, "O arquivo selecionado não foi encontrado."

    ext = p.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Formato inválido ({ext}). Formatos aceitos: JPG, JPEG, PNG e WEBP."

    # Validate file size (max 15MB)
    if p.stat().st_size > 15 * 1024 * 1024:
        return False, "O arquivo de imagem excede o tamanho máximo permitido de 15MB."

    # Validate integrity using PIL
    try:
        with Image.open(p) as img:
            img.verify()
    except Exception as e:
        return False, f"O arquivo selecionado está corrompido ou não é uma imagem válida: {e}"

    return True, ""


def save_client_photo(client_id: int, source_path: str) -> Optional[str]:
    """
    Copy and store client photo in storage/clients/client_{id:03d}/.
    Removes previous photo if any.
    Returns the relative or absolute saved path.
    """
    valid, err = validate_image_file(source_path)
    if not valid:
        raise ValueError(err)

    client_folder = STORAGE_CLIENTS / f"client_{client_id:03d}"
    client_folder.mkdir(parents=True, exist_ok=True)

    # Clean existing photos in client folder
    for existing in client_folder.glob("*"):
        try:
            if existing.is_file():
                existing.unlink()
        except Exception:
            pass

    src_p = Path(source_path)
    dest_name = f"profile{src_p.suffix.lower()}"
    dest_path = client_folder / dest_name
    shutil.copy2(src_p, dest_path)
    return str(dest_path)


def remove_client_photo(client_id: int, current_path: Optional[str] = None):
    """Remove client photo from storage."""
    client_folder = STORAGE_CLIENTS / f"client_{client_id:03d}"
    if client_folder.exists():
        for existing in client_folder.glob("*"):
            try:
                if existing.is_file():
                    existing.unlink()
            except Exception:
                pass


def save_jewelry_photo(jewelry_id: int, source_path: str) -> Optional[str]:
    """
    Copy and store jewelry photo in storage/jewelry/jewelry_{id:03d}/.
    Removes previous photo if any.
    """
    valid, err = validate_image_file(source_path)
    if not valid:
        raise ValueError(err)

    jewelry_folder = STORAGE_JEWELRY / f"jewelry_{jewelry_id:03d}"
    jewelry_folder.mkdir(parents=True, exist_ok=True)

    for existing in jewelry_folder.glob("*"):
        try:
            if existing.is_file():
                existing.unlink()
        except Exception:
            pass

    src_p = Path(source_path)
    dest_name = f"jewelry{src_p.suffix.lower()}"
    dest_path = jewelry_folder / dest_name
    shutil.copy2(src_p, dest_path)
    return str(dest_path)


def remove_jewelry_photo(jewelry_id: int, current_path: Optional[str] = None):
    """Remove jewelry photo from storage."""
    jewelry_folder = STORAGE_JEWELRY / f"jewelry_{jewelry_id:03d}"
    if jewelry_folder.exists():
        for existing in jewelry_folder.glob("*"):
            try:
                if existing.is_file():
                    existing.unlink()
            except Exception:
                pass


def get_default_avatar_pixmap(size: int = 120, text: str = "👤") -> QPixmap:
    """Generate modern fallback avatar pixmap."""
    pix = QPixmap(size, size)
    pix.fill(QColor("#252737"))
    painter = QPainter(pix)
    painter.setPen(QColor("#94a3b8"))
    font = QFont("Segoe UI", int(size * 0.45))
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignCenter, text)
    painter.end()
    return pix


def get_default_jewelry_pixmap(size: int = 120) -> QPixmap:
    """Generate modern fallback jewelry pixmap."""
    return get_default_avatar_pixmap(size=size, text="💎")


def load_pixmap_safe(image_path: Optional[str], default_type: str = "avatar", size: QSize = None) -> QPixmap:
    """Safely load QPixmap from path or return clean default icon."""
    if image_path and Path(image_path).exists():
        pix = QPixmap(str(image_path))
        if not pix.isNull():
            if size:
                return pix.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            return pix

    target_s = size.width() if size else 120
    if default_type == "jewelry":
        return get_default_jewelry_pixmap(size=target_s)
    return get_default_avatar_pixmap(size=target_s)


def create_rounded_pixmap(pixmap: QPixmap, size: int = 100, radius: int = 12) -> QPixmap:
    """Returns a smoothly antialiased rounded or circular pixmap."""
    target = QPixmap(size, size)
    target.fill(Qt.transparent)
    painter = QPainter(target)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    
    scaled = pixmap.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = max(0, (scaled.width() - size) // 2)
    y = max(0, (scaled.height() - size) // 2)
    crop_w = min(size, scaled.width())
    crop_h = min(size, scaled.height())
    painter.drawPixmap(0, 0, scaled.copy(x, y, crop_w, crop_h))
    painter.end()
    return target


class ImageViewerDialog(QDialog):
    """Modern enlarged image viewer dialog with high-DPI scaling."""
    def __init__(self, title: str, image_path: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title or "Visualização Ampliada da Fotografia")
        self.setMinimumSize(600, 600)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        lbl_header = QLabel(title.upper())
        lbl_header.setStyleSheet("color: #8b5cf6; font-size: 15px; font-weight: 700;")
        lbl_header.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_header)

        self.lbl_image = QLabel()
        self.lbl_image.setAlignment(Qt.AlignCenter)
        self.lbl_image.setStyleSheet("background-color: #16171f; border: 1px solid #2f3349; border-radius: 8px;")

        if image_path and Path(image_path).exists():
            pix = QPixmap(str(image_path))
            if not pix.isNull():
                self.lbl_image.setPixmap(pix.scaled(560, 500, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self.lbl_image.setText("Erro ao carregar a imagem.")
        else:
            self.lbl_image.setText("Nenhuma imagem cadastrada.")

        layout.addWidget(self.lbl_image)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.clicked.connect(self.close)
        btn_box.addWidget(btn_close)
        layout.addLayout(btn_box)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def reject(self):
        self.close()

    def closeEvent(self, event):
        event.accept()
        super().reject()

