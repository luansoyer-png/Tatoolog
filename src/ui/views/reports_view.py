from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QDateEdit, QPushButton, QMessageBox, QFileDialog,
    QFrame
)
from PySide6.QtCore import Qt, QDate
from src.database.connection import get_db
from src.database.models import (
    FinancialTransaction, ServiceRecord, Client, Employee,
    Material, Jewelry, Appointment
)
from src.reports.pdf_generator import generate_pdf_report
from src.reports.excel_generator import generate_excel_report
from src.auth.security import log_audit
from src.auth.session import current_session
from src.ui.theme import COLORS


class ReportsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(14)

        header = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("CENTRAL DE RELATÓRIOS & EXPORTAÇÕES")
        lbl_title.setObjectName("h1")
        lbl_sub = QLabel("Exportação executiva em PDF (ReportLab) e planilhas dinâmicas em Excel (.xlsx)")
        lbl_sub.setObjectName("muted")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        header.addLayout(v_title)
        header.addStretch()
        main_layout.addLayout(header)

        # Report Selection Card
        card = QFrame()
        card.setObjectName("card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 20, 20, 20)
        c_layout.setSpacing(14)

        lbl_sec = QLabel("CONFIGURAR RELATÓRIO:")
        lbl_sec.setStyleSheet(f"color: {COLORS['primary_hover']}; font-weight: 700; font-size: 13px;")
        c_layout.addWidget(lbl_sec)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)

        grid.addWidget(QLabel("Tipo de Relatório *:"), 0, 0)
        self.cb_report_type = QComboBox()
        self.cb_report_type.addItems([
            "1. Relatório Financeiro (Fluxo de Caixa, Receitas e Despesas)",
            "2. Relatório de Procedimentos & Atendimentos Realizados",
            "3. Relatório de Clientes Cadastrados",
            "4. Relatório de Funcionários e Profissionais",
            "5. Relatório de Fechamento de Comissões",
            "6. Relatório de Estoque de Materiais e Insumos",
            "7. Relatório de Joias de Body Piercing e Lucratividade",
            "8. Relatório da Agenda de Atendimentos"
        ])
        grid.addWidget(self.cb_report_type, 0, 1, 1, 3)

        grid.addWidget(QLabel("Data Inicial:"), 1, 0)
        self.dt_start = QDateEdit()
        self.dt_start.setCalendarPopup(True)
        self.dt_start.setDisplayFormat("dd/MM/yyyy")
        self.dt_start.setDate(QDate.currentDate().addDays(-30))
        grid.addWidget(self.dt_start, 1, 1)

        grid.addWidget(QLabel("Data Final:"), 1, 2)
        self.dt_end = QDateEdit()
        self.dt_end.setCalendarPopup(True)
        self.dt_end.setDisplayFormat("dd/MM/yyyy")
        self.dt_end.setDate(QDate.currentDate())
        grid.addWidget(self.dt_end, 1, 3)

        c_layout.addLayout(grid)

        # Export Buttons
        b_layout = QHBoxLayout()
        b_layout.addStretch()

        self.btn_pdf = QPushButton("📑 Gerar Relatório em PDF")
        self.btn_pdf.setObjectName("primary")
        self.btn_pdf.setFixedHeight(40)
        self.btn_pdf.clicked.connect(self._export_pdf)
        b_layout.addWidget(self.btn_pdf)

        self.btn_excel = QPushButton("📊 Exportar para Excel (.xlsx)")
        self.btn_excel.setFixedHeight(40)
        self.btn_excel.clicked.connect(self._export_excel)
        b_layout.addWidget(self.btn_excel)

        c_layout.addLayout(b_layout)
        main_layout.addWidget(card)

        # Tips Card
        tips_box = QFrame()
        tips_box.setObjectName("card")
        t_layout = QVBoxLayout(tips_box)
        t_layout.setContentsMargins(14, 12, 14, 12)
        lbl_tip_title = QLabel("💡 Dica de Gestão:")
        lbl_tip_title.setStyleSheet(f"font-weight: 700; color: {COLORS['accent_cyan']};")
        t_layout.addWidget(lbl_tip_title)

        lbl_tip_desc = QLabel(
            "• Os relatórios em PDF possuem layout timbrado com os dados do estúdio configurados nas Configurações Gerais.\n"
            "• As planilhas Excel são formatadas automaticamente com cabeçalhos estilizados, larguras automáticas de colunas e formatação monetária.\n"
            "• Filtre o período desejado acima antes de gerar o documento."
        )
        lbl_tip_desc.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 12px; line-height: 1.4;")
        t_layout.addWidget(lbl_tip_desc)
        main_layout.addWidget(tips_box)

        main_layout.addStretch()

    def _get_dates(self):
        qs = self.dt_start.date()
        s_date = date(qs.year(), qs.month(), qs.day())
        qe = self.dt_end.date()
        e_date = date(qe.year(), qe.month(), qe.day())
        return s_date, e_date

    def _fetch_data(self):
        idx = self.cb_report_type.currentIndex()
        s_date, e_date = self._get_dates()

        headers = []
        rows = []
        summary = []
        title = self.cb_report_type.currentText().split(". ")[1]
        subtitle = f"Período de referência: {s_date.strftime('%d/%m/%Y')} a {e_date.strftime('%d/%m/%Y')}"

        with get_db() as db:
            if idx == 0:  # Finance
                headers = ["ID", "Tipo", "Categoria", "Descrição", "Valor", "Vencimento", "Pagamento", "Forma", "Status"]
                txs = db.query(FinancialTransaction).filter(
                    FinancialTransaction.due_date >= s_date,
                    FinancialTransaction.due_date <= e_date
                ).order_by(FinancialTransaction.due_date).all()

                tot_rev = sum(t.amount for t in txs if t.type == "RECEITA" and t.status == "PAGO")
                tot_exp = sum(t.amount for t in txs if t.type == "DESPESA" and t.status == "PAGO")
                summary = [
                    {"label": "Total Receitas", "value": f"R$ {tot_rev:,.2f}"},
                    {"label": "Total Despesas", "value": f"R$ {tot_exp:,.2f}"},
                    {"label": "Saldo Líquido", "value": f"R$ {(tot_rev - tot_exp):,.2f}"}
                ]
                for t in txs:
                    rows.append([
                        t.id, t.type, t.category, t.description, f"R$ {t.amount:,.2f}",
                        t.due_date.strftime("%d/%m/%Y"),
                        t.payment_date.strftime("%d/%m/%Y") if t.payment_date else "—",
                        t.payment_method or "—", t.status
                    ])

            elif idx == 1:  # Services
                headers = ["ID", "Data", "Cliente", "Tipo", "Procedimento", "Profissional", "Valor Cobrado", "Comissão"]
                services = db.query(ServiceRecord).filter(
                    ServiceRecord.date >= s_date,
                    ServiceRecord.date <= e_date
                ).order_by(ServiceRecord.date.desc()).all()

                tot_charged = sum(s.charged_value for s in services)
                tot_comm = sum(s.employee_commission_value for s in services)
                summary = [
                    {"label": "Atendimentos", "value": str(len(services))},
                    {"label": "Faturamento", "value": f"R$ {tot_charged:,.2f}"},
                    {"label": "Comissões", "value": f"R$ {tot_comm:,.2f}"}
                ]
                for s in services:
                    rows.append([
                        s.id, s.date.strftime("%d/%m/%Y %H:%M"),
                        s.client.name if s.client else "—",
                        s.service_type, s.description,
                        s.employee.name if s.employee else "—",
                        f"R$ {s.charged_value:,.2f}",
                        f"R$ {s.employee_commission_value:,.2f}"
                    ])

            elif idx == 2:  # Clients
                headers = ["ID", "Nome Completo", "CPF", "Nascimento", "Telefone/Whats", "E-mail", "Cadastrado em"]
                clients = db.query(Client).filter_by(active=True).order_by(Client.name).all()
                summary = [{"label": "Total de Clientes Ativos", "value": str(len(clients))}]
                for c in clients:
                    rows.append([
                        c.id, c.name, c.cpf or "—",
                        c.birth_date.strftime("%d/%m/%Y") if c.birth_date else "—",
                        c.whatsapp or c.phone or "—",
                        c.email or "—",
                        c.created_at.strftime("%d/%m/%Y") if c.created_at else "—"
                    ])

            elif idx == 3:  # Employees
                headers = ["ID", "Nome Completo", "Cargo", "Especialidade", "Telefone", "Comissão Padrão", "Status"]
                emps = db.query(Employee).order_by(Employee.name).all()
                summary = [{"label": "Total de Funcionários", "value": str(len(emps))}]
                for e in emps:
                    rows.append([
                        e.id, e.name, e.role_name, e.specialty or "—",
                        e.phone or "—", f"{e.default_commission_rate:.0f}%",
                        "Ativo" if e.active else "Inativo"
                    ])

            elif idx == 4:  # Commissions
                headers = ["ID Atend.", "Data", "Profissional", "Procedimento", "Valor Cobrado", "Comissão", "Status"]
                services = db.query(ServiceRecord).filter(
                    ServiceRecord.date >= s_date,
                    ServiceRecord.date <= e_date
                ).order_by(ServiceRecord.date.desc()).all()
                tot_comm = sum(s.employee_commission_value for s in services)
                summary = [
                    {"label": "Procedimentos", "value": str(len(services))},
                    {"label": "Total Comissões", "value": f"R$ {tot_comm:,.2f}"}
                ]
                for s in services:
                    rows.append([
                        s.id, s.date.strftime("%d/%m/%Y"),
                        s.employee.name if s.employee else "—",
                        s.description, f"R$ {s.charged_value:,.2f}",
                        f"R$ {s.employee_commission_value:,.2f}",
                        "PAGO" if s.commission_paid else "PENDENTE"
                    ])

            elif idx == 5:  # Materials
                headers = ["Código", "Material", "Categoria", "Marca", "Estoque Atual", "Estoque Mín.", "Custo Unit.", "Validade"]
                mats = db.query(Material).filter_by(active=True).order_by(Material.name).all()
                summary = [{"label": "Total de Itens", "value": str(len(mats))}]
                for m in mats:
                    rows.append([
                        m.internal_code or "—", m.name, m.category, m.brand or "—",
                        f"{m.quantity} {m.unit}", f"{m.min_stock} {m.unit}",
                        f"R$ {m.cost_price:,.2f}",
                        m.expiration_date.strftime("%d/%m/%Y") if m.expiration_date else "—"
                    ])

            elif idx == 6:  # Jewelries
                headers = ["SKU", "Nome da Joia", "Categoria", "Material", "Estoque", "Custo", "Preço Venda", "Margem Lucro"]
                jewels = db.query(Jewelry).filter_by(active=True).order_by(Jewelry.name).all()
                tot_peças = sum(j.quantity for j in jewels)
                summary = [
                    {"label": "Modelos", "value": str(len(jewels))},
                    {"label": "Total Peças", "value": str(tot_peças)}
                ]
                for j in jewels:
                    margin = ((j.sale_price - j.cost_price) / j.cost_price * 100.0) if j.cost_price > 0 else 0.0
                    rows.append([
                        j.sku or "—", j.name, j.category, j.material_type or "—",
                        f"{j.quantity} un", f"R$ {j.cost_price:,.2f}",
                        f"R$ {j.sale_price:,.2f}", f"{margin:.0f}%"
                    ])

            else:  # Appointments
                headers = ["ID", "Data", "Horário", "Cliente", "Profissional", "Procedimento", "Status", "Sinal"]
                apps = db.query(Appointment).filter(
                    Appointment.scheduled_date >= s_date,
                    Appointment.scheduled_date <= e_date
                ).order_by(Appointment.scheduled_date, Appointment.start_time).all()
                summary = [{"label": "Total de Agendamentos", "value": str(len(apps))}]
                for a in apps:
                    rows.append([
                        a.id, a.scheduled_date.strftime("%d/%m/%Y"),
                        f"{a.start_time.strftime('%H:%M')} - {a.end_time.strftime('%H:%M')}",
                        a.client.name if a.client else "—",
                        a.employee.name if a.employee else "—",
                        a.service_catalog.name if a.service_catalog else "Personalizado",
                        a.status, f"R$ {a.deposit_amount:,.2f}"
                    ])

        return title, subtitle, headers, rows, summary

    def _export_pdf(self):
        title, subtitle, headers, rows, summary = self._fetch_data()
        default_file = f"Relatorio_{title.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"

        file_path, _ = QFileDialog.getSaveFileName(self, "Salvar Relatório em PDF", default_file, "PDF (*.pdf)")
        if not file_path:
            return

        generate_pdf_report(
            output_path=file_path,
            title=f"RELATÓRIO: {title.upper()}",
            subtitle=subtitle,
            headers=headers,
            data=rows,
            summary_cards=summary
        )

        session = current_session()
        log_audit("REPORT_EXPORT_PDF", f"Relatório PDF '{title}' exportado.", session.user_id, session.username)
        QMessageBox.information(self, "Sucesso", f"Relatório gerado com sucesso em PDF:\n{file_path}")

    def _export_excel(self):
        title, _, headers, rows, _ = self._fetch_data()
        default_file = f"Export_{title.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

        file_path, _ = QFileDialog.getSaveFileName(self, "Salvar Planilha Excel", default_file, "Excel (*.xlsx)")
        if not file_path:
            return

        generate_excel_report(
            output_path=file_path,
            sheet_title=title,
            headers=headers,
            data=rows
        )

        session = current_session()
        log_audit("REPORT_EXPORT_EXCEL", f"Planilha Excel '{title}' exportada.", session.user_id, session.username)
        QMessageBox.information(self, "Sucesso", f"Planilha gerada com sucesso em Excel:\n{file_path}")

