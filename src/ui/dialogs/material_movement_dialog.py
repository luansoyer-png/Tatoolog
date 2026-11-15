from datetime import datetime, date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDoubleSpinBox, QLineEdit, QPushButton, QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import Material, MaterialMovement, FinancialTransaction
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class MaterialMovementDialog(QDialog):
    def __init__(self, material_id: int = None, parent=None):
        super().__init__(parent)
        self.preset_material_id = material_id
        self.setWindowTitle("Lançar Movimentação de Estoque")
        self.setFixedSize(500, 420)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("MOVIMENTAÇÃO DE MATERIAL")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Material *:"), 0, 0)
        self.cb_material = QComboBox()
        self._load_materials()
        grid.addWidget(self.cb_material, 0, 1)

        grid.addWidget(QLabel("Tipo de Movimento *:"), 1, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems(["ENTRADA (Compra / Reposição)", "SAIDA (Descarte / Avaria)", "AJUSTE (Balanço / Inventário)"])
        self.cb_type.currentIndexChanged.connect(self._on_type_changed)
        grid.addWidget(self.cb_type, 1, 1)

        grid.addWidget(QLabel("Quantidade *:"), 2, 0)
        self.sp_qty = QDoubleSpinBox()
        self.sp_qty.setRange(0.01, 999999.0)
        self.sp_qty.setValue(1.0)
        grid.addWidget(self.sp_qty, 2, 1)

        grid.addWidget(QLabel("Custo Unitário (R$):"), 3, 0)
        self.sp_cost = QDoubleSpinBox()
        self.sp_cost.setRange(0.0, 999999.0)
        self.sp_cost.setPrefix("R$ ")
        grid.addWidget(self.sp_cost, 3, 1)

        grid.addWidget(QLabel("Motivo / Observação:"), 4, 0)
        self.txt_reason = QLineEdit()
        self.txt_reason.setPlaceholderText("Ex: Reposição lote mensal, frasco danificado")
        grid.addWidget(self.txt_reason, 4, 1)

        layout.addLayout(grid)

        # Checkbox to automatically register expense in finance
        self.chk_finance = QCheckBox("Lançar despesa automaticamente no Contas a Pagar")
        self.chk_finance.setChecked(True)
        layout.addWidget(self.chk_finance)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Confirmar Movimentação")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_materials(self):
        self.cb_material.clear()
        with get_db() as db:
            mats = db.query(Material).filter_by(active=True).all()
            for m in mats:
                self.cb_material.addItem(f"{m.name} (Atual: {m.quantity} {m.unit})", m.id)
        if self.preset_material_id:
            idx = self.cb_material.findData(self.preset_material_id)
            if idx >= 0:
                self.cb_material.setCurrentIndex(idx)

    def _on_type_changed(self):
        is_entry = "ENTRADA" in self.cb_type.currentText()
        self.chk_finance.setEnabled(is_entry)
        self.chk_finance.setChecked(is_entry)

    def _save(self):
        mat_id = self.cb_material.currentData()
        if not mat_id:
            QMessageBox.warning(self, "Atenção", "Selecione um material.")
            return

        type_text = self.cb_type.currentText()
        qty = self.sp_qty.value()
        cost = self.sp_cost.value()
        reason = self.txt_reason.text().strip()

        session = current_session()
        with get_db() as db:
            m = db.query(Material).filter_by(id=mat_id).first()
            if not m:
                return

            if "ENTRADA" in type_text:
                m_type = "ENTRADA"
                m.quantity += qty
                if cost > 0:
                    m.cost_price = cost
                # Register financial expense if requested
                if self.chk_finance.isChecked() and cost > 0:
                    tot_amount = round(qty * cost, 2)
                    tx = FinancialTransaction(
                        type="DESPESA",
                        category="Compra de materiais",
                        description=f"Compra: {qty} {m.unit} de {m.name}",
                        amount=tot_amount,
                        due_date=date.today(),
                        payment_date=date.today(),
                        payment_method="Pix",
                        status="PAGO",
                        created_by_user_id=session.user_id,
                        notes=f"Lançamento automático de estoque. Motivo: {reason}"
                    )
                    db.add(tx)
            elif "SAIDA" in type_text:
                m_type = "SAIDA"
                if m.quantity < qty:
                    QMessageBox.warning(self, "Estoque Insuficiente", f"Quantidade em estoque ({m.quantity}) é menor que a saída solicitada ({qty}).")
                    return
                m.quantity -= qty
            else:
                m_type = "AJUSTE"
                m.quantity = qty  # Adjustment sets the new exact quantity

            mov = MaterialMovement(
                material_id=m.id,
                type=m_type,
                quantity=qty,
                reason=reason,
                unit_cost=cost if cost > 0 else m.cost_price,
                user_id=session.user_id,
                date=datetime.now()
            )
            db.add(mov)
            db.commit()

            log_audit("MATERIAL_MOVEMENT", f"Movimentação {m_type} de {qty} {m.unit} em '{m.name}'. Novo saldo: {m.quantity}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Movimentação registrada com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(self.txt_reason.text().strip() or self.sp_cost.value() > 0)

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

