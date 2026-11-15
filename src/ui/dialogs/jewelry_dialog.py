from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QTextEdit, QComboBox, QDoubleSpinBox, QSpinBox,
    QPushButton, QMessageBox, QCheckBox, QFrame, QFileDialog
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QCursor

from src.database.connection import get_db
from src.database.models import Jewelry
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS
from src.utils.image_manager import (
    save_jewelry_photo, remove_jewelry_photo, load_pixmap_safe,
    create_rounded_pixmap, ImageViewerDialog, validate_image_file
)


class JewelryDialog(QDialog):
    def __init__(self, jewelry_id: int = None, parent=None):
        super().__init__(parent)
        self.jewelry_id = jewelry_id
        self.current_photo_path = None
        self.pending_photo_file = None
        self.photo_removed = False

        self.setWindowTitle("Editar Joia" if jewelry_id else "Nova Joia para Piercing")
        self.setFixedSize(680, 750)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if jewelry_id:
            self._load_jewelry()
        else:
            self._update_photo_preview(None)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("CADASTRO DE JOIA DE BODY PIERCING")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        # Jewelry Photo Card
        photo_box = QFrame()
        photo_box.setStyleSheet(f"background-color: {COLORS['card']}; border: 1px solid {COLORS['border']}; border-radius: 8px; padding: 10px;")
        p_layout = QHBoxLayout(photo_box)
        p_layout.setContentsMargins(10, 8, 10, 8)
        p_layout.setSpacing(16)

        self.lbl_photo = QLabel()
        self.lbl_photo.setFixedSize(100, 100)
        self.lbl_photo.setAlignment(Qt.AlignCenter)
        self.lbl_photo.setCursor(QCursor(Qt.PointingHandCursor))
        self.lbl_photo.setToolTip("Clique para visualizar a imagem ampliada da joia")
        self.lbl_photo.mousePressEvent = self._on_photo_clicked
        p_layout.addWidget(self.lbl_photo)

        p_info_layout = QVBoxLayout()
        p_info_layout.setSpacing(6)

        lbl_p_title = QLabel("Fotografia do Produto / Joia")
        lbl_p_title.setStyleSheet("font-weight: 700; font-size: 13px; color: #f1f5f9;")
        p_info_layout.addWidget(lbl_p_title)

        lbl_p_sub = QLabel("Formatos: JPG, JPEG, PNG, WEBP. Armazenada individualmente por joia.")
        lbl_p_sub.setStyleSheet("font-size: 11px; color: #94a3b8;")
        p_info_layout.addWidget(lbl_p_sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_select_photo = QPushButton("💎 Selecionar Imagem")
        self.btn_select_photo.clicked.connect(self._select_photo)
        btn_row.addWidget(self.btn_select_photo)

        self.btn_remove_photo = QPushButton("🗑️ Remover")
        self.btn_remove_photo.clicked.connect(self._remove_photo)
        btn_row.addWidget(self.btn_remove_photo)

        self.btn_view_photo = QPushButton("🔍 Ampliar")
        self.btn_view_photo.clicked.connect(self._view_photo_enlarged)
        btn_row.addWidget(self.btn_view_photo)

        btn_row.addStretch()
        p_info_layout.addLayout(btn_row)
        p_layout.addLayout(p_info_layout)
        layout.addWidget(photo_box)

        # Form Fields Grid
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        # Name
        grid.addWidget(QLabel("Nome da Joia *:"), 0, 0)
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Ex: Labret Titânio Topo Zircônia 8mm")
        grid.addWidget(self.txt_name, 0, 1, 1, 3)

        # SKU & Category
        grid.addWidget(QLabel("Código / SKU:"), 1, 0)
        self.txt_sku = QLineEdit()
        self.txt_sku.setPlaceholderText("Ex: JOIA-LAB-01")
        grid.addWidget(self.txt_sku, 1, 1)

        grid.addWidget(QLabel("Categoria *:"), 1, 2)
        self.cb_category = QComboBox()
        self.cb_category.addItems(["Labret", "Argola", "Barbell", "Nostril", "Septum", "Microdermal", "Clicker", "Outros"])
        grid.addWidget(self.cb_category, 1, 3)

        # Material & Brand
        grid.addWidget(QLabel("Material Metálico:"), 2, 0)
        self.cb_material = QComboBox()
        self.cb_material.addItems([
            "Titânio ASTM F136 (Implant Grade)",
            "Titânio G23",
            "Aço Cirúrgico 316L",
            "Ouro 14K / 18K",
            "Bioplast / PTFE",
            "Nióbio",
            "Outro"
        ])
        grid.addWidget(self.cb_material, 2, 1)

        grid.addWidget(QLabel("Marca:"), 2, 2)
        self.txt_brand = QLineEdit()
        self.txt_brand.setPlaceholderText("Ex: Industrial Strength, NeoMetal, BodyCandy")
        grid.addWidget(self.txt_brand, 2, 3)

        # Model & Color
        grid.addWidget(QLabel("Modelo / Topo:"), 3, 0)
        self.txt_model = QLineEdit()
        self.txt_model.setPlaceholderText("Ex: Zircônia Garra, Esfera Lisa, Flor")
        grid.addWidget(self.txt_model, 3, 1)

        grid.addWidget(QLabel("Cor / Anodização:"), 3, 2)
        self.txt_color = QLineEdit()
        self.txt_color.setPlaceholderText("Ex: Prateado Natural, Dourado Anodizado, Rosa")
        grid.addWidget(self.txt_color, 3, 3)

        # Thickness/Gauge & Length/Diameter
        grid.addWidget(QLabel("Espessura (Gauge):"), 4, 0)
        self.txt_thickness = QLineEdit()
        self.txt_thickness.setPlaceholderText("Ex: 1.2mm (16G), 1.6mm (14G)")
        grid.addWidget(self.txt_thickness, 4, 1)

        grid.addWidget(QLabel("Comprimento / Diâmetro:"), 4, 2)
        self.txt_length = QLineEdit()
        self.txt_length.setPlaceholderText("Ex: 6mm, 8mm, 10mm, 12mm")
        grid.addWidget(self.txt_length, 4, 3)

        # Thread Type & Supplier
        grid.addWidget(QLabel("Tipo de Rosca:"), 5, 0)
        self.cb_thread = QComboBox()
        self.cb_thread.addItems(["Rosca Interna", "Sem Rosca (Push-fit / Threadless)", "Rosca Externa", "Articulado / Clicker"])
        grid.addWidget(self.cb_thread, 5, 1)

        grid.addWidget(QLabel("Fornecedor:"), 5, 2)
        self.txt_supplier = QLineEdit()
        self.txt_supplier.setPlaceholderText("Ex: Distribuidora Piercing Brasil")
        grid.addWidget(self.txt_supplier, 5, 3)

        # Quantities and Prices
        grid.addWidget(QLabel("Quantidade Atual:"), 6, 0)
        self.sp_qty = QSpinBox()
        self.sp_qty.setRange(0, 999999)
        self.sp_qty.setValue(5)
        grid.addWidget(self.sp_qty, 6, 1)

        grid.addWidget(QLabel("Estoque Mínimo:"), 6, 2)
        self.sp_min_stock = QSpinBox()
        self.sp_min_stock.setRange(0, 999999)
        self.sp_min_stock.setValue(3)
        grid.addWidget(self.sp_min_stock, 6, 3)

        grid.addWidget(QLabel("Custo de Aquisição (R$):"), 7, 0)
        self.sp_cost = QDoubleSpinBox()
        self.sp_cost.setRange(0.0, 999999.0)
        self.sp_cost.setPrefix("R$ ")
        grid.addWidget(self.sp_cost, 7, 1)

        grid.addWidget(QLabel("Preço de Venda (R$):"), 7, 2)
        self.sp_price = QDoubleSpinBox()
        self.sp_price.setRange(0.0, 999999.0)
        self.sp_price.setPrefix("R$ ")
        self.sp_price.setValue(50.0)
        grid.addWidget(self.sp_price, 7, 3)

        # Lot
        grid.addWidget(QLabel("Lote:"), 8, 0)
        self.txt_lot = QLineEdit()
        self.txt_lot.setPlaceholderText("Ex: LOT-J-2026")
        grid.addWidget(self.txt_lot, 8, 1, 1, 3)

        layout.addLayout(grid)

        layout.addWidget(QLabel("Observações sobre a Joia:"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Notas sobre esterilização em autoclave, polimento, etc.")
        self.txt_notes.setMaximumHeight(50)
        layout.addWidget(self.txt_notes)

        self.chk_active = QCheckBox("Joia Ativa no Estoque")
        self.chk_active.setChecked(True)
        layout.addWidget(self.chk_active)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Joia")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _update_photo_preview(self, path: str = None):
        pix = load_pixmap_safe(path, default_type="jewelry", size=QSize(100, 100))
        rounded_pix = create_rounded_pixmap(pix, size=100, radius=8)
        self.lbl_photo.setPixmap(rounded_pix)

    def _on_photo_clicked(self, event):
        self._view_photo_enlarged()

    def _select_photo(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Fotografia da Joia",
            "",
            "Imagens (*.jpg *.jpeg *.png *.webp);;Todos os Arquivos (*.*)"
        )
        if not file_path:
            return

        valid, err = validate_image_file(file_path)
        if not valid:
            QMessageBox.warning(self, "Imagem Inválida", err)
            return

        self.pending_photo_file = file_path
        self.photo_removed = False
        self._update_photo_preview(file_path)

    def _remove_photo(self):
        self.pending_photo_file = None
        self.photo_removed = True
        self._update_photo_preview(None)

    def _view_photo_enlarged(self):
        active_path = self.pending_photo_file or self.current_photo_path
        name = self.txt_name.text().strip() or "Joia"
        dlg = ImageViewerDialog(f"Joia — {name}", active_path, self)
        dlg.exec()

    def _load_jewelry(self):
        with get_db() as db:
            j = db.query(Jewelry).filter_by(id=self.jewelry_id).first()
            if not j:
                return
            self.txt_name.setText(j.name)
            self.txt_sku.setText(j.sku or "")
            idx = self.cb_category.findText(j.category)
            if idx >= 0:
                self.cb_category.setCurrentIndex(idx)
            idx_m = self.cb_material.findText(j.material_type or "")
            if idx_m >= 0:
                self.cb_material.setCurrentIndex(idx_m)
            self.txt_brand.setText(j.brand or "")
            self.txt_model.setText(j.model or "")
            self.txt_color.setText(j.color or "")
            self.txt_thickness.setText(j.thickness_gauge or "")
            self.txt_length.setText(j.length_diameter or "")
            idx_t = self.cb_thread.findText(j.thread_type or "")
            if idx_t >= 0:
                self.cb_thread.setCurrentIndex(idx_t)
            self.txt_supplier.setText(j.supplier or "")
            self.sp_qty.setValue(j.quantity or 0)
            self.sp_min_stock.setValue(j.min_stock or 3)
            self.sp_cost.setValue(j.cost_price or 0.0)
            self.sp_price.setValue(j.sale_price or 0.0)
            self.txt_lot.setText(j.lot_number or "")
            self.txt_notes.setPlainText(j.notes or "")
            self.chk_active.setChecked(bool(j.active))
            self.current_photo_path = j.photo_path
            self._update_photo_preview(j.photo_path)

    def _save(self):
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "O nome da joia é obrigatório.")
            return

        session = current_session()
        with get_db() as db:
            if self.jewelry_id:
                j = db.query(Jewelry).filter_by(id=self.jewelry_id).first()
                action = "JEWELRY_UPDATED"
            else:
                j = Jewelry()
                db.add(j)
                db.flush()
                action = "JEWELRY_CREATED"

            j.name = name
            j.sku = self.txt_sku.text().strip()
            j.category = self.cb_category.currentText()
            j.material_type = self.cb_material.currentText()
            j.brand = self.txt_brand.text().strip()
            j.model = self.txt_model.text().strip()
            j.color = self.txt_color.text().strip()
            j.thickness_gauge = self.txt_thickness.text().strip()
            j.length_diameter = self.txt_length.text().strip()
            j.thread_type = self.cb_thread.currentText()
            j.supplier = self.txt_supplier.text().strip()
            j.quantity = self.sp_qty.value()
            j.min_stock = self.sp_min_stock.value()
            j.cost_price = self.sp_cost.value()
            j.sale_price = self.sp_price.value()
            j.lot_number = self.txt_lot.text().strip()
            j.notes = self.txt_notes.toPlainText().strip()
            j.active = self.chk_active.isChecked()

            # Handle photo saving/removal
            if self.pending_photo_file:
                try:
                    saved_path = save_jewelry_photo(j.id, self.pending_photo_file)
                    j.photo_path = saved_path
                except Exception as e:
                    QMessageBox.warning(self, "Aviso", f"Não foi possível salvar a imagem: {e}")
            elif self.photo_removed:
                remove_jewelry_photo(j.id)
                j.photo_path = None

            db.commit()
            log_audit(action, f"Joia '{name}' (ID: {j.id}) salva. Preço: R$ {j.sale_price:.2f}", session.user_id, session.username)

        self.accept()

    def _has_unsaved_changes(self) -> bool:
        if self.pending_photo_file or self.photo_removed:
            return True
        if not self.jewelry_id:
            return bool(
                self.txt_name.text().strip() or
                self.txt_sku.text().strip() or
                self.txt_model.text().strip() or
                self.txt_notes.toPlainText().strip()
            )
        return False

    def reject(self):
        self.close()

    def closeEvent(self, event):
        if self._has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                "Alterações não salvas",
                "Existem alterações não salvas. Deseja descartar e fechar?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                event.accept()
                super().reject()
            else:
                event.ignore()
        else:
            event.accept()
            super().reject()
