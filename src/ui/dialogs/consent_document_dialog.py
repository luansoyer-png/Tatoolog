import os
import shutil
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QLineEdit, QTextEdit, QCheckBox, QPushButton,
    QMessageBox, QFileDialog, QFrame
)
from PySide6.QtCore import Qt
from src.database.connection import get_db
from src.database.models import ConsentDocument, Client, ServiceRecord
from src.config import ATTACHMENTS_DIR
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS

TERMO_TATUAGEM_PADRAO = """TERMO DE CONSENTIMENTO LIVRE E ESCLARECIDO PARA PROCEDIMENTO DE TATUAGEM

1. DECLARAÇÃO DE SAÚDE E CIÊNCIA:
Declaro, sob as penas da lei, que gozo de boas condições de saúde, não possuindo doenças infectocontagiosas em fase ativa, cardiopatias graves, epilepsia, diabetes descompensada, hemofilia ou tendência a queloides sem prévio aviso ao profissional.

2. CUIDADOS PÓS-PROCEDIMENTO:
Estou ciente de que a cicatrização adequada depende diretamente dos cuidados higiênicos orientados pelo estúdio (higienização com sabonete neutro, uso de pomada cicatrizante adequada, não exposição solar nem imersão em água de praia/piscina durante 30 dias).

3. NATUREZA DEFINITIVA:
Fui informado(a) de que a tatuagem é um procedimento de caráter definitivo na derme e que pequenas variações de tonalidade podem ocorrer conforme o tipo de pele e cicatrização individual.

4. PROTEÇÃO DE DADOS (LGPD - LEI Nº 13.709/2018):
Autorizo a coleta e armazenamento dos meus dados cadastrais e de saúde estritamente para fins de histórico de atendimento médico-estético e segurança sanitária, com acesso restrito e seguro.
"""

TERMO_PIERCING_PADRAO = """TERMO DE CONSENTIMENTO LIVRE E ESCLARECIDO PARA PROCEDIMENTO DE BODY PIERCING

1. DA PERFURAÇÃO E JOIA:
Declaro ciência de que o procedimento de body piercing consiste em perfuração corporal por agulha esterilizada e colocação de joia biocompatível (Titânio/Aço Cirúrgico).

2. CUIDADOS E HIGIENE:
Comprometo-me a realizar a assepsia diária com soro fisiológico estéril de 2 a 3 vezes ao dia, evitar atritos, pressões, dormir por cima da perfuração e não trocar a joia antes da completa cicatrização indicada pelo profissional.

3. RISCOS E REAÇÕES:
Fui orientado(a) de que inchaço, vermelhidão leve e secreção serosa são reações normais nos primeiros dias e que devo comunicar imediatamente o estúdio em caso de febre ou dor intensa.

4. PROTEÇÃO DE DADOS (LGPD):
Autorizo o tratamento de dados pessoais conforme a Lei 13.709/2018 para registro sanitário obrigatório.
"""

TERMO_USO_IMAGEM = """AUTORIZAÇÃO DE USO DE IMAGEM E DIREITOS AUTORAIS

Autorizo expressamente o estúdio a fotografar e/ou filmar o resultado do procedimento realizado, bem como divulgar referidas imagens em suas redes sociais, website institucional, portfólio e materiais promocionais, sem quaisquer ônus financeiros, resguardando sempre a dignidade e sem exposição de partes íntimas além da área do procedimento.
"""


class ConsentDocumentDialog(QDialog):
    def __init__(self, client_id: int = None, service_id: int = None, parent=None):
        super().__init__(parent)
        self.preset_client_id = client_id
        self.preset_service_id = service_id
        self.setWindowTitle("Emissão de Termo de Consentimento & LGPD")
        self.setFixedSize(700, 720)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.attached_signed_file = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        lbl_title = QLabel("DOCUMENTO DE CONSENTIMENTO & AUTORIZAÇÃO LEGAL")
        lbl_title.setStyleSheet(f"color: {COLORS['primary_hover']}; font-size: 16px; font-weight: 700;")
        layout.addWidget(lbl_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        # Client
        grid.addWidget(QLabel("Cliente *:"), 0, 0)
        self.cb_client = QComboBox()
        self._load_clients()
        grid.addWidget(self.cb_client, 0, 1, 1, 3)

        # Template Type
        grid.addWidget(QLabel("Modelo de Termo:"), 1, 0)
        self.cb_template = QComboBox()
        self.cb_template.addItems([
            "Termo de Consentimento - Tatuagem",
            "Termo de Consentimento - Piercing",
            "Autorização de Uso de Imagem / Portfólio",
            "Termo Completo (Procedimento + Imagem + LGPD)"
        ])
        self.cb_template.currentIndexChanged.connect(self._on_template_changed)
        grid.addWidget(self.cb_template, 1, 1, 1, 3)

        # Title
        grid.addWidget(QLabel("Título do Documento:"), 2, 0)
        self.txt_title = QLineEdit()
        self.txt_title.setText("Termo de Consentimento e Responsabilidade - Tatuagem")
        grid.addWidget(self.txt_title, 2, 1, 1, 3)

        layout.addLayout(grid)

        # Minor Section Box
        self.minor_box = QFrame()
        self.minor_box.setObjectName("card")
        self.minor_box.setStyleSheet(f"QFrame#card {{ background-color: rgba(245, 158, 11, 0.08); border: 1px solid rgba(245, 158, 11, 0.3); border-radius: 6px; padding: 10px; }}")
        m_layout = QGridLayout(self.minor_box)
        m_layout.setHorizontalSpacing(10)
        m_layout.setVerticalSpacing(6)

        self.chk_minor = QCheckBox("Cliente Menor de Idade (Exige Responsável Legal presente)")
        self.chk_minor.setStyleSheet(f"color: {COLORS['warning']}; font-weight: 700;")
        self.chk_minor.toggled.connect(self._on_minor_toggled)
        m_layout.addWidget(self.chk_minor, 0, 0, 1, 4)

        m_layout.addWidget(QLabel("Nome do Responsável Legal:"), 1, 0)
        self.txt_guardian_name = QLineEdit()
        self.txt_guardian_name.setEnabled(False)
        m_layout.addWidget(self.txt_guardian_name, 1, 1)

        m_layout.addWidget(QLabel("CPF do Responsável:"), 1, 2)
        self.txt_guardian_cpf = QLineEdit()
        self.txt_guardian_cpf.setEnabled(False)
        m_layout.addWidget(self.txt_guardian_cpf, 1, 3)

        layout.addWidget(self.minor_box)

        # Image usage permission checkbox
        self.chk_image = QCheckBox("Autorizo o uso de imagem para portfólio e redes sociais do estúdio")
        self.chk_image.setChecked(True)
        layout.addWidget(self.chk_image)

        # Content text edit
        layout.addWidget(QLabel("Texto do Termo (Totalmente editável conforme necessidade):"))
        self.txt_content = QTextEdit()
        self.txt_content.setText(TERMO_TATUAGEM_PADRAO)
        layout.addWidget(self.txt_content)

        # Signature attachment
        sign_layout = QHBoxLayout()
        self.btn_attach_signed = QPushButton("📎 Anexar Documento Assinado (PDF ou Foto)")
        self.btn_attach_signed.clicked.connect(self._attach_signed_file)
        sign_layout.addWidget(self.btn_attach_signed)

        self.lbl_signed_status = QLabel("Nenhum arquivo de assinatura anexado.")
        self.lbl_signed_status.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 11px;")
        sign_layout.addWidget(self.lbl_signed_status)
        sign_layout.addStretch()
        layout.addLayout(sign_layout)

        # Bottom actions
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar e Registrar Termo")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self._save)
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def _load_clients(self):
        self.cb_client.clear()
        with get_db() as db:
            clients = db.query(Client).filter_by(active=True).all()
            for c in clients:
                self.cb_client.addItem(f"{c.name} (CPF: {c.cpf or 'N/I'})", c.id)
        if self.preset_client_id:
            idx = self.cb_client.findData(self.preset_client_id)
            if idx >= 0:
                self.cb_client.setCurrentIndex(idx)

    def _on_template_changed(self):
        t = self.cb_template.currentText()
        if "Tatuagem" in t:
            self.txt_title.setText("Termo de Consentimento e Responsabilidade - Tatuagem")
            self.txt_content.setText(TERMO_TATUAGEM_PADRAO)
        elif "Piercing" in t:
            self.txt_title.setText("Termo de Consentimento e Responsabilidade - Body Piercing")
            self.txt_content.setText(TERMO_PIERCING_PADRAO)
        elif "Imagem" in t:
            self.txt_title.setText("Autorização de Uso de Imagem e Voz")
            self.txt_content.setText(TERMO_USO_IMAGEM)
        else:
            self.txt_title.setText("Termo Integrado de Atendimento, Consentimento e Imagem")
            self.txt_content.setText(f"{TERMO_TATUAGEM_PADRAO}\n\n{TERMO_USO_IMAGEM}")

    def _on_minor_toggled(self, checked: bool):
        self.txt_guardian_name.setEnabled(checked)
        self.txt_guardian_cpf.setEnabled(checked)

    def _attach_signed_file(self):
        f, _ = QFileDialog.getOpenFileName(
            self, "Selecionar Termo Assinado", "",
            "Documentos e Imagens (*.pdf *.png *.jpg *.jpeg);;Todos (*)"
        )
        if f:
            self.attached_signed_file = f
            self.lbl_signed_status.setText(f"Anexado: {Path(f).name}")
            self.lbl_signed_status.setStyleSheet(f"color: {COLORS['success']}; font-weight: 600;")

    def _save(self):
        client_id = self.cb_client.currentData()
        title = self.txt_title.text().strip()
        content = self.txt_content.toPlainText().strip()

        if not client_id or not title or not content:
            QMessageBox.warning(self, "Atenção", "Preencha o cliente, título e o texto do termo.")
            return

        is_minor = self.chk_minor.isChecked()
        g_name = self.txt_guardian_name.text().strip()
        g_cpf = self.txt_guardian_cpf.text().strip()

        if is_minor and (not g_name or not g_cpf):
            QMessageBox.warning(self, "Responsável Legal", "Para clientes menores de idade, é obrigatório informar o nome e CPF do responsável legal.")
            return

        session = current_session()
        with get_db() as db:
            doc = ConsentDocument(
                client_id=client_id,
                service_record_id=self.preset_service_id,
                title=title,
                content_text=content,
                is_minor=is_minor,
                guardian_name=g_name if is_minor else None,
                guardian_cpf=g_cpf if is_minor else None,
                image_authorized=self.chk_image.isChecked(),
                signed_date=datetime.now()
            )

            if self.attached_signed_file:
                p = Path(self.attached_signed_file)
                if p.exists():
                    dest_name = f"doc_{int(datetime.now().timestamp())}_{p.name}"
                    dest_path = ATTACHMENTS_DIR / dest_name
                    shutil.copy2(p, dest_path)
                    doc.attached_file_path = str(dest_path)

            db.add(doc)
            db.commit()

            log_audit("CONSENT_DOCUMENT_REGISTERED", f"Termo '{title}' emitido para cliente ID: {client_id}", session.user_id, session.username)

        QMessageBox.information(self, "Sucesso", "Termo de consentimento e LGPD registrado com sucesso!")
        self.accept()

    def _has_unsaved_changes(self) -> bool:
        return bool(self.attached_signed_file or (hasattr(self, "txt_guardian_name") and self.txt_guardian_name.text().strip()))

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

