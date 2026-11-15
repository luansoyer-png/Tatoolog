import os
import sys
from pathlib import Path

# Base Paths
if getattr(sys, 'frozen', False):
    # Executing as PyInstaller .exe
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    # Executing as python script
    BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ATTACHMENTS_DIR = DATA_DIR / "attachments"
ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)

BACKUPS_DIR = DATA_DIR / "backups"
BACKUPS_DIR.mkdir(parents=True, exist_ok=True)

# Storage Directory Hierarchy (Section 7.5)
STORAGE_DIR = BASE_DIR / "storage"
STORAGE_CLIENTS = STORAGE_DIR / "clients"
STORAGE_JEWELRY = STORAGE_DIR / "jewelry"
STORAGE_SERVICES = STORAGE_DIR / "services"

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
STORAGE_CLIENTS.mkdir(parents=True, exist_ok=True)
STORAGE_JEWELRY.mkdir(parents=True, exist_ok=True)
STORAGE_SERVICES.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "tatoolog.db"
DB_URL = f"sqlite:///{DB_PATH.as_posix()}"

APP_NAME = "Tatoolog"
APP_VERSION = "1.0.0"
APP_TITLE = f"{APP_NAME} — Gestão para Estúdio de Tatuagem e Piercing"

# Roles standard definitions
DEFAULT_ROLES = [
    {
        "name": "Administrador",
        "description": "Acesso total ao sistema e configurações avançadas",
        "is_system": True,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": True,
            "clients_delete": True,
            "services_view": True,
            "services_create": True,
            "catalog_view": True,
            "catalog_edit": True,
            "agenda_view": True,
            "agenda_edit": True,
            "materials_view": True,
            "materials_edit": True,
            "materials_movement": True,
            "jewelry_view": True,
            "jewelry_edit": True,
            "jewelry_movement": True,
            "financial_view": True,
            "financial_edit": True,
            "commissions_view": True,
            "commissions_pay": True,
            "employees_view": True,
            "employees_edit": True,
            "reports_view": True,
            "documents_view": True,
            "documents_edit": True,
            "backup_manage": True,
            "settings_manage": True,
        }
    },
    {
        "name": "Gerente",
        "description": "Supervisão operacional, gestão de agenda, clientes e relatórios",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": True,
            "clients_delete": False,
            "services_view": True,
            "services_create": True,
            "catalog_view": True,
            "catalog_edit": True,
            "agenda_view": True,
            "agenda_edit": True,
            "materials_view": True,
            "materials_edit": True,
            "materials_movement": True,
            "jewelry_view": True,
            "jewelry_edit": True,
            "jewelry_movement": True,
            "financial_view": True,
            "financial_edit": True,
            "commissions_view": True,
            "commissions_pay": True,
            "employees_view": True,
            "employees_edit": False,
            "reports_view": True,
            "documents_view": True,
            "documents_edit": True,
            "backup_manage": False,
            "settings_manage": False,
        }
    },
    {
        "name": "Recepcionista",
        "description": "Atendimento, cadastro de clientes, agendamentos e emissão de termos",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": True,
            "clients_delete": False,
            "services_view": True,
            "services_create": True,
            "catalog_view": True,
            "catalog_edit": False,
            "agenda_view": True,
            "agenda_edit": True,
            "materials_view": False,
            "materials_edit": False,
            "materials_movement": False,
            "jewelry_view": True,
            "jewelry_edit": False,
            "jewelry_movement": True,
            "financial_view": False,
            "financial_edit": False,
            "commissions_view": False,
            "commissions_pay": False,
            "employees_view": False,
            "employees_edit": False,
            "reports_view": False,
            "documents_view": True,
            "documents_edit": True,
            "backup_manage": False,
            "settings_manage": False,
        }
    },
    {
        "name": "Tatuador",
        "description": "Profissional tatuador: visualização de clientes, serviços, agenda própria e termos",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": True,
            "clients_delete": False,
            "services_view": True,
            "services_create": True,
            "catalog_view": True,
            "catalog_edit": False,
            "agenda_view": True,
            "agenda_edit": True,
            "materials_view": True,
            "materials_edit": False,
            "materials_movement": True,
            "jewelry_view": False,
            "jewelry_edit": False,
            "jewelry_movement": False,
            "financial_view": False,
            "financial_edit": False,
            "commissions_view": True,
            "commissions_pay": False,
            "employees_view": False,
            "employees_edit": False,
            "reports_view": False,
            "documents_view": True,
            "documents_edit": True,
            "backup_manage": False,
            "settings_manage": False,
        }
    },
    {
        "name": "Piercer",
        "description": "Profissional body piercer: clientes, procedimentos, joias e agenda",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": True,
            "clients_delete": False,
            "services_view": True,
            "services_create": True,
            "catalog_view": True,
            "catalog_edit": False,
            "agenda_view": True,
            "agenda_edit": True,
            "materials_view": True,
            "materials_edit": False,
            "materials_movement": True,
            "jewelry_view": True,
            "jewelry_edit": False,
            "jewelry_movement": True,
            "financial_view": False,
            "financial_edit": False,
            "commissions_view": True,
            "commissions_pay": False,
            "employees_view": False,
            "employees_edit": False,
            "reports_view": False,
            "documents_view": True,
            "documents_edit": True,
            "backup_manage": False,
            "settings_manage": False,
        }
    },
    {
        "name": "Estoquista",
        "description": "Gestão de materiais e joias, compras e movimentações de estoque",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": False,
            "clients_edit": False,
            "clients_delete": False,
            "services_view": False,
            "services_create": False,
            "catalog_view": False,
            "catalog_edit": False,
            "agenda_view": False,
            "agenda_edit": False,
            "materials_view": True,
            "materials_edit": True,
            "materials_movement": True,
            "jewelry_view": True,
            "jewelry_edit": True,
            "jewelry_movement": True,
            "financial_view": False,
            "financial_edit": False,
            "commissions_view": False,
            "commissions_pay": False,
            "employees_view": False,
            "employees_edit": False,
            "reports_view": True,
            "documents_view": False,
            "documents_edit": False,
            "backup_manage": False,
            "settings_manage": False,
        }
    },
    {
        "name": "Financeiro",
        "description": "Gestão financeira, comissões, faturamento e relatórios contábeis",
        "is_system": False,
        "permissions": {
            "dashboard_view": True,
            "clients_view": True,
            "clients_edit": False,
            "clients_delete": False,
            "services_view": True,
            "services_create": False,
            "catalog_view": True,
            "catalog_edit": False,
            "agenda_view": True,
            "agenda_edit": False,
            "materials_view": True,
            "materials_edit": False,
            "materials_movement": False,
            "jewelry_view": True,
            "jewelry_edit": False,
            "jewelry_movement": False,
            "financial_view": True,
            "financial_edit": True,
            "commissions_view": True,
            "commissions_pay": True,
            "employees_view": True,
            "employees_edit": False,
            "reports_view": True,
            "documents_view": False,
            "documents_edit": False,
            "backup_manage": True,
            "settings_manage": False,
        }
    }
]

PERMISSION_LABELS = {
    "dashboard_view": "Visualizar Dashboard",
    "birthdays_view": "Visualizar Aniversariantes do Mês",
    "clients_view": "Visualizar Clientes",
    "clients_edit": "Cadastrar / Editar Clientes",
    "clients_delete": "Desativar Clientes",
    "services_view": "Visualizar Fichas de Atendimento",
    "services_create": "Registrar Procedimentos / Atendimentos",
    "catalog_view": "Visualizar Catálogo de Serviços",
    "catalog_edit": "Editar Catálogo de Serviços",
    "agenda_view": "Visualizar Agenda",
    "agenda_edit": "Criar / Alterar Agendamentos",
    "materials_view": "Visualizar Estoque de Materiais",
    "materials_edit": "Cadastrar / Editar Materiais",
    "materials_movement": "Lançar Entradas / Saídas de Materiais",
    "jewelry_view": "Visualizar Estoque de Joias",
    "jewelry_edit": "Cadastrar / Editar Joias",
    "jewelry_movement": "Lançar Entradas / Vendas de Joias",
    "financial_view": "Visualizar Módulo Financeiro",
    "financial_edit": "Lançar / Baixar Contas e Despesas",
    "commissions_view": "Visualizar Comissões",
    "commissions_pay": "Pagar e Dar Baixa em Comissões",
    "employees_view": "Visualizar Funcionários",
    "employees_edit": "Cadastrar / Editar Funcionários e Permissões",
    "reports_view": "Gerar Relatórios (PDF / Excel)",
    "documents_view": "Visualizar Documentos e Termos LGPD",
    "documents_edit": "Criar / Editar Termos de Consentimento",
    "backup_manage": "Gerenciar Backups e Restauração",
    "settings_manage": "Configurações Gerais do Sistema",
}

