from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QTextEdit, QComboBox, QDoubleSpinBox, QSpinBox,
    QPushButton, QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import ServiceCatalog
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class ServiceCatalogDialog(QDialog):
    def __init__(self, service_id: int = None, parent=None):
        super().__init__(parent)
        self.service_id = service_id
        self.setWindowTitle("Editar Serviço" if service_id else "Novo Serviço no Catálogo")
        self.setFixedSize(540, 520)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        if service_id:
            self._load_service()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("CATÁLOGO DE SERVIÇOS & PROCEDIMENTOS")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Nome do Serviço *:"), 0, 0)
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Ex: Tatuagem Pequena, Piercing Nostril")
        grid.addWidget(self.txt_name, 0, 1, 1, 3)

        grid.addWidget(QLabel("Categoria *:"), 1, 0)
        self.cb_category = QComboBox()
        self.cb_category.addItems(["Tatuagem", "Piercing", "Troca de joia", "Manutenção", "Retoque", "Outros"])
        grid.addWidget(self.cb_category, 1, 1)

        grid.addWidget(QLabel("Preço Padrão (R$):"), 1, 2)
        self.sp_price = QDoubleSpinBox()
        self.sp_price.setRange(0.0, 999999.0)
        self.sp_price.setPrefix("R$ ")
        self.sp_price.setValue(150.0)
        grid.addWidget(self.sp_price, 1, 3)

        grid.addWidget(QLabel("Duração Estimada:"), 2, 0)
        self.sp_duration = QSpinBox()
        self.sp_duration.setRange(5, 720)
        self.sp_duration.setSuffix(" min")
        self.sp_duration.setValue(60)
        grid.addWidget(self.sp_duration, 2, 1)

        grid.addWidget(QLabel("Comissão Padrão:"), 2, 2)
        self.sp_commission = QDoubleSpinBox()
        self.sp_commission.setRange(0.0, 100.0)
        self.sp_commission.setSuffix(" %")
        self.sp_commission.setValue(50.0)
        grid.addWidget(self.sp_commission, 2, 3)

        grid.addWidget(QLabel("Habilitado para:"), 3, 0)
        self.txt_roles = QLineEdit()
        self.txt_roles.setPlaceholderText("Tatuador, Piercer")
        self.txt_roles.setText("Tatuador, Piercer")
        grid.addWidget(self.txt_roles, 3, 1, 1, 3)

        layout.addLayout(grid)

        layout.addWidget(QLabel("Descrição Detalhada do Procedimento:"))
        self.txt_description = QTextEdit()
        self.txt_description.setPlaceholderText("Descrição dos cuidados, técnica, materiais inclusos, etc.")
        self.txt_description.setMaximumHeight(80)
        layout.addWidget(self.txt_description)

        self.chk_active = QCheckBox("Serviço Ativo no Catálogo")
        self.chk_active.setChecked(True)
        layout.addWidget(self.chk_active)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar Serviço")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_service(self):
        with get_db() as db:
            s = db.query(ServiceCatalog).filter_by(id=self.service_id).first()
            if not s:
                return
            self.txt_name.setText(s.name)
            idx = self.cb_category.findText(s.category)
            if idx >= 0:
                self.cb_category.setCurrentIndex(idx)
            self.sp_price.setValue(s.default_price or 0.0)
            self.sp_duration.setValue(s.estimated_duration_min or 60)
            self.sp_commission.setValue(s.default_commission_rate or 50.0)
            self.txt_roles.setText(s.enabled_roles or "")
            self.txt_description.setPlainText(s.description or "")
            self.chk_active.setChecked(bool(s.active))

    def _save(self):
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Atenção", "O nome do serviço é obrigatório.")
            return

        session = current_session()
        with get_db() as db:
            if self.service_id:
                s = db.query(ServiceCatalog).filter_by(id=self.service_id).first()
                action = "SERVICE_CATALOG_UPDATED"
            else:
                s = ServiceCatalog()
                db.add(s)
                action = "SERVICE_CATALOG_CREATED"

            s.name = name
            s.category = self.cb_category.currentText()
            s.default_price = self.sp_price.value()
            s.estimated_duration_min = self.sp_duration.value()
            s.default_commission_rate = self.sp_commission.value()
            s.enabled_roles = self.txt_roles.text().strip()
            s.description = self.txt_description.toPlainText().strip()
            s.active = self.chk_active.isChecked()

            db.commit()
            log_audit(action, f"Serviço '{name}' ({s.category}) salvo.", session.user_id, session.username)

        self.accept()

    def _has_unsaved_changes(self) -> bool:
        if not self.service_id:
            return bool(self.txt_name.text().strip() or self.txt_description.toPlainText().strip())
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

