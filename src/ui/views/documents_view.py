import os
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QFileDialog, QDialog, QTextEdit
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import ConsentDocument
from src.ui.dialogs.consent_document_dialog import ConsentDocumentDialog
from src.reports.pdf_generator import generate_pdf_report
from src.auth.session import current_session
from src.ui.theme import COLORS


class DocumentsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_doc_id = None
        self._init_ui()
        self.load_documents()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("DOCUMENTOS, TERMOS DE CONSENTIMENTO & LGPD")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Termos de responsabilidade, autorização de imagem e regras para menores")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()

        self.btn_new = QPushButton("+ Emitir Novo Termo")
        self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self._create_document)
        header.addWidget(self.btn_new)
        main_layout.addLayout(header)

        # Search Bar
        s_layout = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Pesquisar documento por título ou cliente...")
        self.txt_search.textChanged.connect(self.load_documents)
        s_layout.addWidget(self.txt_search)
        main_layout.addLayout(s_layout)

        # Table
        self.tbl_docs = QTableWidget(0, 7)
        self.tbl_docs.setHorizontalHeaderLabels([
            "ID", "Data Emissão", "Título do Termo", "Cliente", "Menor de Idade", "Uso de Imagem", "Anexo Assinado"
        ])
        self.tbl_docs.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_docs.itemSelectionChanged.connect(self._on_item_selected)
        main_layout.addWidget(self.tbl_docs)

        # Action Buttons
        btn_bar = QHBoxLayout()
        self.btn_view_text = QPushButton("📄 Ler Conteúdo do Termo")
        self.btn_view_text.clicked.connect(self._view_content)
        btn_bar.addWidget(self.btn_view_text)

        self.btn_export_pdf = QPushButton("🖨️ Exportar Termo em PDF")
        self.btn_export_pdf.clicked.connect(self._export_pdf)
        btn_bar.addWidget(self.btn_export_pdf)

        self.btn_open_file = QPushButton("📎 Abrir Arquivo Anexado")
        self.btn_open_file.clicked.connect(self._open_attached)
        btn_bar.addWidget(self.btn_open_file)

        btn_bar.addStretch()
        main_layout.addLayout(btn_bar)

    def load_documents(self):
        txt = self.txt_search.text().strip().lower()
        self.tbl_docs.setRowCount(0)

        with get_db() as db:
            docs = db.query(ConsentDocument).order_by(ConsentDocument.signed_date.desc()).all()

            for d in docs:
                c_name = d.client.name if d.client else "—"
                if txt and (txt not in d.title.lower() and txt not in c_name.lower()):
                    continue

                r = self.tbl_docs.rowCount()
                self.tbl_docs.insertRow(r)

                it_id = QTableWidgetItem(str(d.id))
                it_id.setData(Qt.UserRole, d.id)
                self.tbl_docs.setItem(r, 0, it_id)
                self.tbl_docs.setItem(r, 1, QTableWidgetItem(d.signed_date.strftime("%d/%m/%Y %H:%M")))
                self.tbl_docs.setItem(r, 2, QTableWidgetItem(d.title))
                self.tbl_docs.setItem(r, 3, QTableWidgetItem(c_name))

                minor_str = f"Sim ({d.guardian_name})" if d.is_minor else "Não (Maior)"
                self.tbl_docs.setItem(r, 4, QTableWidgetItem(minor_str))

                img_str = "Autorizado" if d.image_authorized else "Não Autorizado"
                self.tbl_docs.setItem(r, 5, QTableWidgetItem(img_str))

                has_att = "Sim (Anexo Salvo)" if d.attached_file_path else "Não"
                self.tbl_docs.setItem(r, 6, QTableWidgetItem(has_att))

    def _on_item_selected(self):
        items = self.tbl_docs.selectedItems()
        if not items:
            self.selected_doc_id = None
            return
        row = self.tbl_docs.currentRow()
        self.selected_doc_id = self.tbl_docs.item(row, 0).data(Qt.UserRole)

    def _create_document(self):
        dlg = ConsentDocumentDialog(parent=self)
        if dlg.exec():
            self.load_documents()

    def _view_content(self):
        if not self.selected_doc_id:
            QMessageBox.warning(self, "Atenção", "Selecione um termo na tabela.")
            return

        with get_db() as db:
            d = db.query(ConsentDocument).filter_by(id=self.selected_doc_id).first()
            if not d:
                return

            info = f"{d.title.upper()}\n"
            info += f"Data: {d.signed_date.strftime('%d/%m/%Y %H:%M')}\n"
            info += f"Cliente: {d.client.name if d.client else 'N/I'} (CPF: {d.client.cpf if d.client else ''})\n"
            if d.is_minor:
                info += f"Responsável Legal: {d.guardian_name} (CPF: {d.guardian_cpf})\n"
            info += f"Autorização de Uso de Imagem: {'SIM' if d.image_authorized else 'NÃO'}\n"
            info += f"───────────────────────────────────────────────\n\n"
            info += d.content_text

            dlg = QDialog(self)
            dlg.setWindowTitle(d.title)
            dlg.setFixedSize(600, 500)
            l = QVBoxLayout(dlg)
            t = QTextEdit()
            t.setReadOnly(True)
            t.setPlainText(info)
            l.addWidget(t)
            btn_close = QPushButton("Fechar")
            btn_close.clicked.connect(dlg.accept)
            l.addWidget(btn_close)
            dlg.exec()

    def _export_pdf(self):
        if not self.selected_doc_id:
            QMessageBox.warning(self, "Atenção", "Selecione um termo na tabela.")
            return

        with get_db() as db:
            d = db.query(ConsentDocument).filter_by(id=self.selected_doc_id).first()
            if not d:
                return

            c_name = d.client.name if d.client else "Cliente"
            default_name = f"Termo_{d.id}_{c_name.replace(' ', '_')}.pdf"

            file_path, _ = QFileDialog.getSaveFileName(self, "Salvar Termo em PDF", default_name, "PDF (*.pdf)")
            if not file_path:
                return

            # Format rows as paragraphs for the PDF template
            content_lines = d.content_text.split("\n\n")
            table_data = [[line] for line in content_lines if line.strip()]

            sub = f"Cliente: {c_name} • Data: {d.signed_date.strftime('%d/%m/%Y %H:%M')}"
            if d.is_minor:
                sub += f" • Responsável: {d.guardian_name} (CPF: {d.guardian_cpf})"

            generate_pdf_report(
                output_path=file_path,
                title=d.title,
                subtitle=sub,
                headers=["Cláusulas e Declarações Legais"],
                data=table_data,
                col_widths=[18 * 28.34]  # full width points
            )

        QMessageBox.information(self, "Sucesso", f"Termo exportado com sucesso em PDF:\n{file_path}")

    def _open_attached(self):
        if not self.selected_doc_id:
            QMessageBox.warning(self, "Atenção", "Selecione um termo na tabela.")
            return

        with get_db() as db:
            d = db.query(ConsentDocument).filter_by(id=self.selected_doc_id).first()
            if not d or not d.attached_file_path:
                QMessageBox.information(self, "Sem Anexo", "Este termo não possui arquivo digitalizado anexado.")
                return

            p = Path(d.attached_file_path)
            if not p.exists():
                QMessageBox.warning(self, "Não Encontrado", "O arquivo anexado não foi encontrado no disco.")
                return

            os.startfile(str(p))

