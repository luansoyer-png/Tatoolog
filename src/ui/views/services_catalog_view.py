from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import ServiceCatalog
from src.ui.dialogs.service_catalog_dialog import ServiceCatalogDialog
from src.ui.theme import COLORS


class ServicesCatalogView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_service_id = None
        self._init_ui()
        self.load_services()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("CATÁLOGO DE SERVIÇOS & PROCEDIMENTOS")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Tabela de preços padrão, tempos de sessão e comissões do estúdio")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new = QPushButton("+ Novo Serviço no Catálogo")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_service)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Search Bar
        s_layout = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Pesquisar serviço ou categoria...")
        self.txt_search.textChanged.connect(self.load_services)
        s_layout.addWidget(self.txt_search)
        main_layout.addLayout(s_layout)

        # Table
        self.tbl_services = QTableWidget(0, 7)
        self.tbl_services.setHorizontalHeaderLabels([
            "ID", "Nome do Procedimento", "Categoria", "Preço Padrão", "Duração Estimada", "Comissão Padrão", "Habilitado Para"
        ])
        self.tbl_services.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_services.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_services)

        # Action Buttons
        btn_bar = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Editar Serviço")
        self.btn_edit.clicked.connect(self._edit_service)
        btn_bar.addWidget(self.btn_edit)

        self.btn_disable = QPushButton("🚫 Desativar")
        self.btn_disable.setObjectName("danger")
        self.btn_disable.clicked.connect(self._disable_service)
        btn_bar.addWidget(self.btn_disable)

        btn_bar.addStretch()
        main_layout.addLayout(btn_bar)

    def load_services(self):
        txt = self.txt_search.text().strip().lower()
        self.tbl_services.setRowCount(0)

        with get_db() as db:
            q = db.query(ServiceCatalog).filter_by(active=True)
            services = q.order_by(ServiceCatalog.category, ServiceCatalog.name).all()

            for s in services:
                if txt and (txt not in s.name.lower() and txt not in s.category.lower()):
                    continue

                r = self.tbl_services.rowCount()
                self.tbl_services.insertRow(r)

                it_id = QTableWidgetItem(str(s.id))
                it_id.setData(Qt.UserRole, s.id)
                self.tbl_services.setItem(r, 0, it_id)
                self.tbl_services.setItem(r, 1, QTableWidgetItem(s.name))
                self.tbl_services.setItem(r, 2, QTableWidgetItem(s.category))
                self.tbl_services.setItem(r, 3, QTableWidgetItem(f"R$ {s.default_price:,.2f}"))
                self.tbl_services.setItem(r, 4, QTableWidgetItem(f"{s.estimated_duration_min} min"))
                self.tbl_services.setItem(r, 5, QTableWidgetItem(f"{s.default_commission_rate:.0f}%"))
                self.tbl_services.setItem(r, 6, QTableWidgetItem(s.enabled_roles or "Todos"))

    def _on_item_selected(self):
        items = self.tbl_services.selectedItems()
        if not items:
            self.selected_service_id = None
            return
        row = self.tbl_services.currentRow()
        self.selected_service_id = self.tbl_services.item(row, 0).data(Qt.UserRole)

    def _create_service(self):
        dlg = ServiceCatalogDialog(parent=self)
        if dlg.exec():
            self.load_services()

    def _edit_service(self):
        if not self.selected_service_id:
            QMessageBox.warning(self, "Atenção", "Selecione um serviço na tabela.")
            return
        dlg = ServiceCatalogDialog(service_id=self.selected_service_id, parent=self)
        if dlg.exec():
            self.load_services()

    def _disable_service(self):
        if not self.selected_service_id:
            return
        reply = QMessageBox.question(self, "Desativar Serviço", "Deseja remover este serviço do catálogo ativo?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with get_db() as db:
                s = db.query(ServiceCatalog).filter_by(id=self.selected_service_id).first()
                if s:
                    s.active = False
                    db.commit()
            self.load_services()

