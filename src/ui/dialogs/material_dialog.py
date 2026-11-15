from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QTextEdit, QComboBox, QDoubleSpinBox, QDateEdit,
    QPushButton, QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import Material
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class MaterialDialog(QDialog):
    def __init__(self, material_id: int = None, parent=None):
        super().__init__(parent)
        self.material_id = material_id
        self.setWindowTitle("Editar Material" if material_id else "Novo Material de Estoque")
        self.setFixedSize(620, 640)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if material_id:
            self._load_material()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("FICHA DE MATERIAL / INSUMO")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Nome do Material *:"), 0, 0)
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Ex: Tinta Preto Linha 30ml, Cartucho 03RL")
        grid.addWidget(self.txt_name, 0, 1, 1, 3)

        grid.addWidget(QLabel("Código / Ref:"), 1, 0)
        self.txt_code = QLineEdit()
        self.txt_code.setPlaceholderText("Ex: MAT-0012")
        grid.addWidget(self.txt_code, 1, 1)

        grid.addWidget(QLabel("Categoria *:"), 1, 2)
        self.cb_category = QComboBox()
        self.cb_category.addItems([
            "Agulhas", "Cartuchos", "Tintas", "Luvas", "Máscaras",
            "Produtos de higienização", "Materiais descartáveis", "Equipamentos", "Outros"
        ])
        grid.addWidget(self.cb_category, 1, 3)

        grid.addWidget(QLabel("Marca:"), 2, 0)
        self.txt_brand = QLineEdit()
        self.txt_brand.setPlaceholderText("Ex: Electric Ink, Cheyenne, Hornet")
        grid.addWidget(self.txt_brand, 2, 1)

        grid.addWidget(QLabel("Fornecedor:"), 2, 2)
        self.txt_supplier = QLineEdit()
        self.txt_supplier.setPlaceholderText("Ex: Distribuidora Tattoo Sul")
        grid.addWidget(self.txt_supplier, 2, 3)

        grid.addWidget(QLabel("Quantidade Atual:"), 3, 0)
        self.sp_qty = QDoubleSpinBox()
        self.sp_qty.setRange(0.0, 999999.0)
        self.sp_qty.setValue(10.0)
        grid.addWidget(self.sp_qty, 3, 1)

        grid.addWidget(QLabel("Unidade de Medida:"), 3, 2)
        self.cb_unit = QComboBox()
        self.cb_unit.addItems(["un", "cx", "pacote", "ml", "par", "rolo"])
        grid.addWidget(self.cb_unit, 3, 3)

        grid.addWidget(QLabel("Preço de Custo (R$):"), 4, 0)
        self.sp_cost = QDoubleSpinBox()
        self.sp_cost.setRange(0.0, 999999.0)
        self.sp_cost.setPrefix("R$ ")
        grid.addWidget(self.sp_cost, 4, 1)

        grid.addWidget(QLabel("Estoque Mínimo (Alerta):"), 4, 2)
        self.sp_min_stock = QDoubleSpinBox()
        self.sp_min_stock.setRange(0.0, 999999.0)
        self.sp_min_stock.setValue(5.0)
        grid.addWidget(self.sp_min_stock, 4, 3)

        grid.addWidget(QLabel("Lote:"), 5, 0)
        self.txt_lot = QLineEdit()
        self.txt_lot.setPlaceholderText("Ex: LOTE-2026A")
        grid.addWidget(self.txt_lot, 5, 1)

        grid.addWidget(QLabel("Data de Validade:"), 5, 2)
        self.dt_exp = QDateEdit()
        self.dt_exp.setCalendarPopup(True)
        self.dt_exp.setDisplayFormat("dd/MM/yyyy")
        self.dt_exp.setDate(QDate.currentDate().addYears(2))
        grid.addWidget(self.dt_exp, 5, 3)

        grid.addWidget(QLabel("Localização no Estoque:"), 6, 0)
        self.txt_location = QLineEdit()
        self.txt_location.setPlaceholderText("Ex: Armário 2 - Prateleira B")
        grid.addWidget(self.txt_location, 6, 1, 1, 3)

        layout.addLayout(grid)

        layout.addWidget(QLabel("Observações Técnicas / Anotações:"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Notas sobre armazenamento, esterilização, etc.")
        self.txt_notes.setMaximumHeight(70)
        layout.addWidget(self.txt_notes)

        self.chk_active = QCheckBox("Material Ativo no Catálogo")
        self.chk_active.setChecked(True)
        layout.addWidget(self.chk_active)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Material")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_material(self):
        with get_db() as db:
            m = db.query(Material).filter_by(id=self.material_id).first()
            if not m:
                return
            self.txt_name.setText(m.name)
            self.txt_code.setText(m.internal_code or "")
            idx = self.cb_category.findText(m.category)
            if idx >= 0:
                self.cb_category.setCurrentIndex(idx)
            self.txt_brand.setText(m.brand or "")
            self.txt_supplier.setText(m.supplier or "")
            self.sp_qty.setValue(m.quantity or 0.0)
            idx_u = self.cb_unit.findText(m.unit or "un")
            if idx_u >= 0:
                self.cb_unit.setCurrentIndex(idx_u)
            self.sp_cost.setValue(m.cost_price or 0.0)
            self.sp_min_stock.setValue(m.min_stock or 5.0)
            self.txt_lot.setText(m.lot_number or "")
            if m.expiration_date:
                self.dt_exp.setDate(QDate(m.expiration_date.year, m.expiration_date.month, m.expiration_date.day))
            self.txt_location.setText(m.location or "")
            self.txt_notes.setPlainText(m.notes or "")
            self.chk_active.setChecked(bool(m.active))

    def _save(self):
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "O nome do material é obrigatório.")
            return

        qexp = self.dt_exp.date()
        exp_d = date(qexp.year(), qexp.month(), qexp.day())

        session = current_session()
        with get_db() as db:
            if self.material_id:
                m = db.query(Material).filter_by(id=self.material_id).first()
                action = "MATERIAL_UPDATED"
            else:
                m = Material()
                db.add(m)
                action = "MATERIAL_CREATED"

            m.name = name
            m.internal_code = self.txt_code.text().strip()
            m.category = self.cb_category.currentText()
            m.brand = self.txt_brand.text().strip()
            m.supplier = self.txt_supplier.text().strip()
            m.quantity = self.sp_qty.value()
            m.unit = self.cb_unit.currentText()
            m.cost_price = self.sp_cost.value()
            m.min_stock = self.sp_min_stock.value()
            m.lot_number = self.txt_lot.text().strip()
            m.expiration_date = exp_d
            m.location = self.txt_location.text().strip()
            m.notes = self.txt_notes.toPlainText().strip()
            m.active = self.chk_active.isChecked()

            db.commit()
            log_audit(action, f"Material '{name}' salvo.", session.user_id, session.username)

        self.accept()

    def _has_unsaved_changes(self) -> bool:
        if not self.material_id:
            return bool(
                self.txt_name.text().strip() or
                self.txt_code.text().strip() or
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

