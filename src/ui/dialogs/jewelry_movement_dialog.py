from datetime import datetime, date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPushButton,
    QMessageBox
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import Jewelry, JewelryMovement, FinancialTransaction
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class JewelryMovementDialog(QDialog):
    def __init__(self, jewelry_id: int = None, parent=None):
        super().__init__(parent)
        self.preset_jewelry_id = jewelry_id
        self.setWindowTitle("Lançar Movimentação de Joia / Venda")
        self.setFixedSize(500, 460)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("MOVIMENTAÇÃO / VENDA DE JOIA")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Joia *:"), 0, 0)
        self.cb_jewelry = QComboBox()
        self._load_jewelries()
        self.cb_jewelry.currentIndexChanged.connect(self._on_jewelry_changed)
        grid.addWidget(self.cb_jewelry, 0, 1)

        grid.addWidget(QLabel("Tipo de Movimento *:"), 1, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems([
            "VENDA_DIRETA (Balcão)",
            "ENTRADA (Compra / Reposição)",
            "SAIDA (Avaria / Descarte)",
            "AJUSTE (Balanço)"
        ])
        self.cb_type.currentIndexChanged.connect(self._on_type_changed)
        grid.addWidget(self.cb_type, 1, 1)

        grid.addWidget(QLabel("Quantidade *:"), 2, 0)
        self.sp_qty = QSpinBox()
        self.sp_qty.setRange(1, 999999)
        self.sp_qty.setValue(1)
        self.sp_qty.valueChanged.connect(self._recalc_total)
        grid.addWidget(self.sp_qty, 2, 1)

        grid.addWidget(QLabel("Valor Unitário (R$):"), 3, 0)
        self.sp_unit_price = QDoubleSpinBox()
        self.sp_unit_price.setRange(0.0, 999999.0)
        self.sp_unit_price.setPrefix("R$ ")
        self.sp_unit_price.valueChanged.connect(self._recalc_total)
        grid.addWidget(self.sp_unit_price, 3, 1)

        self.lbl_pay_method = QLabel("Forma de Pagamento:")
        grid.addWidget(self.lbl_pay_method, 4, 0)
        self.cb_payment = QComboBox()
        self.cb_payment.addItems(["Pix", "Cartão de Crédito", "Cartão de Débito", "Dinheiro", "Transferência"])
        grid.addWidget(self.cb_payment, 4, 1)

        grid.addWidget(QLabel("Observação / Cliente:"), 5, 0)
        self.txt_notes = QLineEdit()
        self.txt_notes.setPlaceholderText("Ex: Venda avulsa para cliente balcão")
        grid.addWidget(self.txt_notes, 5, 1)

        layout.addLayout(grid)

        # Total label
        self.lbl_total = QLabel("Total da Operação: R$ 0,00")
        self.lbl_total.setStyleSheet(f"color: {COLORS['success']}; font-weight: 700; font-size: 15px;")
        layout.addWidget(self.lbl_total)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Confirmar Lançamento")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

        self._on_jewelry_changed()
        self._on_type_changed()

    def _load_jewelries(self):
        self.cb_jewelry.clear()
        with get_db() as db:
            jewels = db.query(Jewelry).filter_by(active=True).all()
            for j in jewels:
                self.cb_jewelry.addItem(f"{j.name} (Saldo: {j.quantity})", j.id)
        if self.preset_jewelry_id:
            idx = self.cb_jewelry.findData(self.preset_jewelry_id)
            if idx >= 0:
                self.cb_jewelry.setCurrentIndex(idx)

    def _on_jewelry_changed(self):
        jid = self.cb_jewelry.currentData()
        if not jid:
            return
        with get_db() as db:
            j = db.query(Jewelry).filter_by(id=jid).first()
            if j:
                if "ENTRADA" in self.cb_type.currentText():
                    self.sp_unit_price.setValue(j.cost_price or 0.0)
                else:
                    self.sp_unit_price.setValue(j.sale_price or 0.0)
        self._recalc_total()

    def _on_type_changed(self):
        is_sale = "VENDA" in self.cb_type.currentText()
        self.lbl_pay_method.setVisible(is_sale)
        self.cb_payment.setVisible(is_sale)
        self._on_jewelry_changed()

    def _recalc_total(self):
        tot = self.sp_qty.value() * self.sp_unit_price.value()
        self.lbl_total.setText(f"Total da Operação: R$ {tot:.2f}")

    def _save(self):
        jid = self.cb_jewelry.currentData()
        if not jid:
            QMessageBox.warning(self, "Atenção", "Selecione uma joia.")
            return

        type_text = self.cb_type.currentText()
        qty = self.sp_qty.value()
        unit_price = self.sp_unit_price.value()
        notes = self.txt_notes.text().strip()
        tot_amount = round(qty * unit_price, 2)

        session = current_session()
        with get_db() as db:
            j = db.query(Jewelry).filter_by(id=jid).first()
            if not j:
                return

            if "VENDA" in type_text:
                m_type = "VENDA_DIRETA"
                if j.quantity < qty:
                    QMessageBox.warning(self, "Estoque Insuficiente", f"Estoque atual de '{j.name}' é {j.quantity}. Impossível vender {qty}.")
                    return
                j.quantity -= qty

                # Automatically record financial revenue
                tx = FinancialTransaction(
                    type="RECEITA",
                    category="Venda de joias",
                    description=f"Venda de Joia: {qty}x {j.name}",
                    amount=tot_amount,
                    due_date=date.today(),
                    payment_date=date.today(),
                    payment_method=self.cb_payment.currentText(),
                    status="PAGO",
                    created_by_user_id=session.user_id,
                    notes=notes or "Venda balcão de joias"
                )
                db.add(tx)
                db.flush()

            elif "ENTRADA" in type_text:
                m_type = "ENTRADA"
                j.quantity += qty
                if unit_price > 0:
                    j.cost_price = unit_price
                # Financial expense for buying jewelries
                tx = FinancialTransaction(
                    type="DESPESA",
                    category="Compra de joias",
                    description=f"Compra de Joias: {qty}x {j.name}",
                    amount=tot_amount,
                    due_date=date.today(),
                    payment_date=date.today(),
                    payment_method="Pix",
                    status="PAGO",
                    created_by_user_id=session.user_id,
                    notes=notes or "Reposição de estoque de joias"
                )
                db.add(tx)
                db.flush()

            elif "SAIDA" in type_text:
                m_type = "SAIDA"
                if j.quantity < qty:
                    QMessageBox.warning(self, "Estoque Insuficiente", f"Estoque atual de '{j.name}' é {j.quantity}.")
                    return
                j.quantity -= qty
            else:
                m_type = "AJUSTE"
                j.quantity = qty

            mov = JewelryMovement(
                jewelry_id=j.id,
                type=m_type,
                quantity=qty,
                unit_price=unit_price,
                user_id=session.user_id,
                notes=notes,
                date=datetime.now()
            )
            db.add(mov)
            db.commit()

            log_audit("JEWELRY_MOVEMENT", f"Movimento {m_type} de {qty} un em '{j.name}'. Saldo: {j.quantity}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Operação com joia registrada com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(self.txt_notes.text().strip() or self.sp_qty.value() > 1)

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

