import os
import shutil
from datetime import datetime, date
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDoubleSpinBox, QTextEdit, QLineEdit, QPushButton,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QFileDialog, QListWidget, QFrame, QScrollArea, QWidget, QApplication
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import (
    ServiceRecord, Client, Employee, ServiceCatalog, Material,
    MaterialMovement, ServiceMaterialUsed, Jewelry, JewelryMovement,
    ServiceJewelryUsed, ServicePhoto, FinancialTransaction, Appointment
)
from src.config import ATTACHMENTS_DIR
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class ServiceRecordDialog(QDialog):
    def __init__(self, client_id: int = None, appointment_id: int = None, parent=None):
        super().__init__(parent)
        self.preset_client_id = client_id
        self.preset_appointment_id = appointment_id
        self.setWindowTitle("Registrar Atendimento / Procedimento Realizado")
        screen = QApplication.primaryScreen()
        screen_height = screen.availableGeometry().height() if screen else 768
        self.setMaximumHeight(int(screen_height * 0.88))
        self.resize(840, min(720, int(screen_height * 0.85)))
        self.setMinimumWidth(700)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.selected_photos = []  # list of local filepaths to copy
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(10)

        title_lbl = QLabel("FICHA DE PROCEDIMENTO / ATENDIMENTO TÉCNICO")
        title_lbl.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        main_layout.addWidget(title_lbl)

        # Scroll Area for the extensive procedure form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(4, 4, 10, 4)
        layout.setSpacing(12)

        # Top section: Client, Artist, Category, Description
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        grid.addWidget(QLabel("Cliente *:"), 0, 0)
        self.cb_client = QComboBox()
        self._load_clients()
        grid.addWidget(self.cb_client, 0, 1)

        grid.addWidget(QLabel("Profissional Responsável *:"), 0, 2)
        self.cb_employee = QComboBox()
        self._load_employees()
        self.cb_employee.currentIndexChanged.connect(self._recalc_commission)
        grid.addWidget(self.cb_employee, 0, 3)

        grid.addWidget(QLabel("Tipo de Serviço *:"), 1, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems(["Tatuagem", "Piercing", "Troca de joia", "Manutenção", "Retoque", "Outro"])
        grid.addWidget(self.cb_type, 1, 1)

        grid.addWidget(QLabel("Modelo / Catálogo:"), 1, 2)
        self.cb_catalog = QComboBox()
        self._load_catalog()
        self.cb_catalog.currentIndexChanged.connect(self._on_catalog_selected)
        grid.addWidget(self.cb_catalog, 1, 3)

        layout.addLayout(grid)

        # Description
        layout.addWidget(QLabel("Descrição do Procedimento (Local no corpo, estilo, detalhes) *: "))
        self.txt_description = QLineEdit()
        self.txt_description.setPlaceholderText("Ex: Tatuagem oriental dragão no antebraço esquerdo / Piercing Conch orelha direita")
        layout.addWidget(self.txt_description)

        # Financial values & Commission calculation box
        calc_box = QFrame()
        calc_box.setObjectName("card")
        calc_box.setStyleSheet(f"QFrame#card {{ background-color: {COLORS['bg_card']}; border: 1px solid {COLORS['border']}; border-radius: 8px; padding: 10px; }}")
        c_layout = QGridLayout(calc_box)
        c_layout.setHorizontalSpacing(14)
        c_layout.setVerticalSpacing(8)

        c_layout.addWidget(QLabel("Valor Cobrado (R$):"), 0, 0)
        self.sp_price = QDoubleSpinBox()
        self.sp_price.setRange(0.0, 999999.0)
        self.sp_price.setPrefix("R$ ")
        self.sp_price.setValue(250.0)
        self.sp_price.valueChanged.connect(self._recalc_commission)
        c_layout.addWidget(self.sp_price, 0, 1)

        c_layout.addWidget(QLabel("Forma de Pagamento:"), 0, 2)
        self.cb_payment = QComboBox()
        self.cb_payment.addItems(["Pix", "Cartão de Crédito", "Cartão de Débito", "Dinheiro", "Transferência"])
        c_layout.addWidget(self.cb_payment, 0, 3)

        c_layout.addWidget(QLabel("Comissão do Artista (%):"), 1, 0)
        self.sp_comm_rate = QDoubleSpinBox()
        self.sp_comm_rate.setRange(0.0, 100.0)
        self.sp_comm_rate.setSuffix(" %")
        self.sp_comm_rate.setValue(50.0)
        self.sp_comm_rate.valueChanged.connect(self._recalc_commission)
        c_layout.addWidget(self.sp_comm_rate, 1, 1)

        self.lbl_comm_result = QLabel("Comissão: R$ 125,00  |  Estúdio: R$ 125,00")
        self.lbl_comm_result.setStyleSheet(f"color: {COLORS['accent_cyan']}; font-weight: 700; font-size: 13px;")
        c_layout.addWidget(self.lbl_comm_result, 1, 2, 1, 2)

        layout.addWidget(calc_box)

        # Materials Consumed (Stock automatic deduction)
        mat_header = QHBoxLayout()
        lbl_mat = QLabel("Materiais Consumidos (Desconto Automático no Estoque):")
        lbl_mat.setStyleSheet(f"font-weight: 700; color: {COLORS['text_primary']};")
        mat_header.addWidget(lbl_mat)
        mat_header.addStretch()

        self.cb_add_material = QComboBox()
        self._load_available_materials()
        mat_header.addWidget(self.cb_add_material)

        self.sp_mat_qty = QDoubleSpinBox()
        self.sp_mat_qty.setRange(0.1, 999.0)
        self.sp_mat_qty.setValue(1.0)
        mat_header.addWidget(self.sp_mat_qty)

        btn_add_mat = QPushButton("+ Adicionar Material")
        btn_add_mat.clicked.connect(self._add_material_row)
        mat_header.addWidget(btn_add_mat)
        layout.addLayout(mat_header)

        self.tbl_materials = QTableWidget(0, 3)
        self.tbl_materials.setHorizontalHeaderLabels(["Material", "Quantidade", "Remover"])
        self.tbl_materials.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_materials.setMaximumHeight(110)
        layout.addWidget(self.tbl_materials)

        # Jewelry Used (Piercing)
        j_header = QHBoxLayout()
        lbl_j = QLabel("Joia Utilizada no Procedimento (Se aplicável):")
        lbl_j.setStyleSheet(f"font-weight: 700; color: {COLORS['text_primary']};")
        j_header.addWidget(lbl_j)
        j_header.addStretch()

        self.cb_add_jewelry = QComboBox()
        self._load_available_jewelries()
        j_header.addWidget(self.cb_add_jewelry)

        btn_add_j = QPushButton("+ Vincular Joia")
        btn_add_j.clicked.connect(self._add_jewelry_row)
        j_header.addWidget(btn_add_j)
        layout.addLayout(j_header)

        self.tbl_jewelries = QTableWidget(0, 3)
        self.tbl_jewelries.setHorizontalHeaderLabels(["Joia", "Qtd", "Remover"])
        self.tbl_jewelries.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_jewelries.setMaximumHeight(90)
        layout.addWidget(self.tbl_jewelries)

        # Observations
        layout.addWidget(QLabel("Observações do Procedimento / Recomendações pós-cicatrização:"))
        self.txt_obs = QTextEdit()
        self.txt_obs.setPlaceholderText("Anotações de agulha utilizada, lote de tinta, higienização pós-procedimento...")
        self.txt_obs.setMaximumHeight(65)
        layout.addWidget(self.txt_obs)

        # Photo Attachments
        photo_header = QHBoxLayout()
        lbl_photo = QLabel("Fotografias do Resultado / Documentos:")
        lbl_photo.setStyleSheet(f"font-weight: 700; color: {COLORS['text_primary']};")
        photo_header.addWidget(lbl_photo)
        photo_header.addStretch()

        btn_attach_photo = QPushButton("📷 Anexar Fotos / Documentos")
        btn_attach_photo.clicked.connect(self._attach_photos)
        photo_header.addWidget(btn_attach_photo)
        layout.addLayout(photo_header)

        self.list_photos = QListWidget()
        self.list_photos.setMaximumHeight(70)
        layout.addWidget(self.list_photos)

        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

        # Bottom buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Concluir e Salvar Procedimento")
        self.btn_save.setObjectName("primary")
        self.btn_save.setFixedHeight(38)
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        main_layout.addLayout(btn_layout)

        self._recalc_commission()

    def _load_clients(self):
        self.cb_client.clear()
        with get_db() as db:
            clients = db.query(Client).filter_by(active=True).order_by(Client.name).all()
            for c in clients:
                self.cb_client.addItem(f"{c.name} (CPF: {c.cpf or 'N/I'})", c.id)
        if self.preset_client_id:
            idx = self.cb_client.findData(self.preset_client_id)
            if idx >= 0:
                self.cb_client.setCurrentIndex(idx)

    def _load_employees(self):
        self.cb_employee.clear()
        with get_db() as db:
            emps = db.query(Employee).filter_by(active=True).all()
            for e in emps:
                self.cb_employee.addItem(f"{e.name} ({e.role_name})", e.id)

    def _load_catalog(self):
        self.cb_catalog.clear()
        self.cb_catalog.addItem("— Selecione um Serviço Padrão —", None)
        with get_db() as db:
            services = db.query(ServiceCatalog).filter_by(active=True).all()
            for s in services:
                self.cb_catalog.addItem(f"{s.name} (R$ {s.default_price:.2f})", s.id)

    def _on_catalog_selected(self):
        sid = self.cb_catalog.currentData()
        if not sid:
            return
        with get_db() as db:
            s = db.query(ServiceCatalog).filter_by(id=sid).first()
            if s:
                self.txt_description.setText(s.name)
                self.sp_price.setValue(s.default_price or 0.0)
                idx_t = self.cb_type.findText(s.category)
                if idx_t >= 0:
                    self.cb_type.setCurrentIndex(idx_t)
                if s.default_commission_rate:
                    self.sp_comm_rate.setValue(s.default_commission_rate)

    def _load_available_materials(self):
        self.cb_add_material.clear()
        with get_db() as db:
            mats = db.query(Material).filter_by(active=True).all()
            for m in mats:
                self.cb_add_material.addItem(f"{m.name} (Estoque: {m.quantity} {m.unit})", m.id)

    def _load_available_jewelries(self):
        self.cb_add_jewelry.clear()
        self.cb_add_jewelry.addItem("— Selecionar Joia —", None)
        with get_db() as db:
            jewels = db.query(Jewelry).filter_by(active=True).all()
            for j in jewels:
                self.cb_add_jewelry.addItem(f"{j.name} (Estoque: {j.quantity})", j.id)

    def _add_material_row(self):
        mat_id = self.cb_add_material.currentData()
        if not mat_id:
            return
        mat_text = self.cb_add_material.currentText()
        qty = self.sp_mat_qty.value()

        row = self.tbl_materials.rowCount()
        self.tbl_materials.insertRow(row)

        item_name = QTableWidgetItem(mat_text)
        item_name.setData(Qt.UserRole, mat_id)
        self.tbl_materials.setItem(row, 0, item_name)

        item_qty = QTableWidgetItem(str(qty))
        self.tbl_materials.setItem(row, 1, item_qty)

        btn_del = QPushButton("X")
        btn_del.setObjectName("danger")
        btn_del.setFixedSize(30, 24)
        btn_del.clicked.connect(lambda: self.tbl_materials.removeRow(self.tbl_materials.currentRow()))
        self.tbl_materials.setCellWidget(row, 2, btn_del)

    def _add_jewelry_row(self):
        j_id = self.cb_add_jewelry.currentData()
        if not j_id:
            return
        j_text = self.cb_add_jewelry.currentText()

        row = self.tbl_jewelries.rowCount()
        self.tbl_jewelries.insertRow(row)

        item_name = QTableWidgetItem(j_text)
        item_name.setData(Qt.UserRole, j_id)
        self.tbl_jewelries.setItem(row, 0, item_name)

        item_qty = QTableWidgetItem("1")
        self.tbl_jewelries.setItem(row, 1, item_qty)

        btn_del = QPushButton("X")
        btn_del.setObjectName("danger")
        btn_del.setFixedSize(30, 24)
        btn_del.clicked.connect(lambda: self.tbl_jewelries.removeRow(self.tbl_jewelries.currentRow()))
        self.tbl_jewelries.setCellWidget(row, 2, btn_del)

    def _attach_photos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Selecionar Fotografias ou Documentos", "",
            "Imagens e Documentos (*.png *.jpg *.jpeg *.pdf *.webp);;Todos os Arquivos (*)"
        )
        for f in files:
            if f not in self.selected_photos:
                self.selected_photos.append(f)
                self.list_photos.addItem(Path(f).name)

    def _recalc_commission(self):
        emp_id = self.cb_employee.currentData()
        rate = self.sp_comm_rate.value()
        if emp_id and self.cb_employee.currentIndex() >= 0:
            with get_db() as db:
                e = db.query(Employee).filter_by(id=emp_id).first()
                if e and e.default_commission_rate and rate == 50.0:
                    rate = e.default_commission_rate
                    self.sp_comm_rate.setValue(rate)

        price = self.sp_price.value()
        comm_val = round((price * rate) / 100.0, 2)
        studio_val = round(price - comm_val, 2)

        self.lbl_comm_result.setText(f"Comissão Artista: R$ {comm_val:.2f}  |  Estúdio: R$ {studio_val:.2f}")

    def _save(self):
        client_id = self.cb_client.currentData()
        emp_id = self.cb_employee.currentData()
        desc = self.txt_description.text().strip()

        if not client_id or not emp_id or not desc:
            QMessageBox.warning(self, "Atenção", "Preencha o cliente, profissional e a descrição do procedimento.")
            return

        price = self.sp_price.value()
        rate = self.sp_comm_rate.value()
        comm_val = round((price * rate) / 100.0, 2)
        studio_val = round(price - comm_val, 2)
        srv_type = self.cb_type.currentText()
        pay_method = self.cb_payment.currentText()

        session = current_session()
        with get_db() as db:
            # 1. Create Service Record
            sr = ServiceRecord(
                client_id=client_id,
                employee_id=emp_id,
                service_catalog_id=self.cb_catalog.currentData(),
                appointment_id=self.preset_appointment_id,
                date=datetime.now(),
                service_type=srv_type,
                description=desc,
                charged_value=price,
                payment_method=pay_method,
                employee_commission_rate=rate,
                employee_commission_value=comm_val,
                studio_net_value=studio_val,
                observations=self.txt_obs.toPlainText().strip()
            )
            db.add(sr)
            db.flush()

            # 2. Materials used and automatic stock deduction
            for r in range(self.tbl_materials.rowCount()):
                item_name = self.tbl_materials.item(r, 0)
                item_qty = self.tbl_materials.item(r, 1)
                mat_id = item_name.data(Qt.UserRole)
                qty = float(item_qty.text())

                mat = db.query(Material).filter_by(id=mat_id).first()
                if mat:
                    mat.quantity = max(0.0, mat.quantity - qty)
                    # Record service material used
                    smu = ServiceMaterialUsed(
                        service_record_id=sr.id,
                        material_id=mat.id,
                        quantity=qty
                    )
                    db.add(smu)
                    # Record movement
                    mm = MaterialMovement(
                        material_id=mat.id,
                        type="CONSUMO_SERVICO",
                        quantity=qty,
                        reason=f"Consumo em {srv_type} - Cliente ID: {client_id}",
                        unit_cost=mat.cost_price,
                        user_id=session.user_id,
                        service_record_id=sr.id,
                        date=datetime.now()
                    )
                    db.add(mm)

            # 3. Jewelry used and automatic stock deduction
            for r in range(self.tbl_jewelries.rowCount()):
                item_name = self.tbl_jewelries.item(r, 0)
                item_qty = self.tbl_jewelries.item(r, 1)
                j_id = item_name.data(Qt.UserRole)
                qty = int(item_qty.text())

                jewel = db.query(Jewelry).filter_by(id=j_id).first()
                if jewel:
                    jewel.quantity = max(0, jewel.quantity - qty)
                    sju = ServiceJewelryUsed(
                        service_record_id=sr.id,
                        jewelry_id=jewel.id,
                        quantity=qty,
                        charged_price=jewel.sale_price or 0.0
                    )
                    db.add(sju)
                    jm = JewelryMovement(
                        jewelry_id=jewel.id,
                        type="CONSUMO_PROCEDIMENTO",
                        quantity=qty,
                        unit_price=jewel.sale_price or 0.0,
                        user_id=session.user_id,
                        service_record_id=sr.id,
                        notes=f"Aplicação em {srv_type} para cliente ID: {client_id}",
                        date=datetime.now()
                    )
                    db.add(jm)

            # 4. Save photos to attachments folder
            for p_path in self.selected_photos:
                p = Path(p_path)
                if p.exists():
                    dest_name = f"srv_{sr.id}_{int(datetime.now().timestamp())}_{p.name}"
                    dest_path = ATTACHMENTS_DIR / dest_name
                    shutil.copy2(p, dest_path)
                    photo = ServicePhoto(
                        service_record_id=sr.id,
                        client_id=client_id,
                        file_path=str(dest_path),
                        description=f"Foto do resultado: {desc}"
                    )
                    db.add(photo)

            # 5. Financial Revenue creation
            fin_category = "Serviços de tatuagem" if srv_type == "Tatuagem" else "Serviços de piercing"
            tx = FinancialTransaction(
                type="RECEITA",
                category=fin_category,
                description=f"{srv_type}: {desc}",
                amount=price,
                due_date=date.today(),
                payment_date=date.today(),
                payment_method=pay_method,
                status="PAGO",
                client_id=client_id,
                employee_id=emp_id,
                service_record_id=sr.id,
                created_by_user_id=session.user_id,
                notes=f"Comissão calculada: R$ {comm_val:.2f} ({rate}%) para profissional ID: {emp_id}"
            )
            db.add(tx)

            # 6. If linked to an appointment, mark appointment as CONCLUIDO
            if self.preset_appointment_id:
                app = db.query(Appointment).filter_by(id=self.preset_appointment_id).first()
                if app:
                    app.status = "CONCLUIDO"

            db.commit()
            log_audit("SERVICE_COMPLETED", f"Procedimento '{desc}' registrado. Valor: R$ {price:.2f}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Procedimento finalizado e registrado com sucesso!\nEstoque atualizado e receita lançada no financeiro.")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(
            self.txt_description.text().strip() or
            self.selected_photos or
            self.txt_obs.toPlainText().strip() or
            (hasattr(self, "materials_used") and len(self.materials_used) > 0) or
            (hasattr(self, "jewelry_used") and len(self.jewelry_used) > 0)
        )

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

