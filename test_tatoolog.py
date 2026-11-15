import sys
from pathlib import Path
from datetime import datetime, date, time

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from src.database.connection import init_db, get_db
from src.database.models import (
    User, Role, Employee, Client, Material, Jewelry,
    ServiceCatalog, ServiceRecord, Appointment, FinancialTransaction,
    ConsentDocument
)
from src.auth.security import hash_password, verify_password, authenticate_user
from src.reports.pdf_generator import generate_pdf_report
from src.reports.excel_generator import generate_excel_report
from src.backup.backup_manager import BackupManager

def run_tests():
    print("=== TEST 1: Database Initialization ===")
    init_db()
    print("Database initialized successfully.")

    with get_db() as db:
        role_count = db.query(Role).count()
        service_count = db.query(ServiceCatalog).count()
        print(f"Roles initialized: {role_count}, Default services: {service_count}")
        assert role_count >= 7, "Roles failed to initialize"
        assert service_count >= 8, "Services failed to initialize"

    print("\n=== TEST 2: Security & Password Hashing ===")
    raw_pwd = "SenhaForteMaster2026!"
    hashed = hash_password(raw_pwd)
    print(f"Hashed format: {hashed[:30]}...")
    assert verify_password(raw_pwd, hashed), "Password verification failed"
    assert not verify_password("wrong", hashed), "Invalid password accepted"
    print("Password hashing & verification OK.")

    print("\n=== TEST 3: User & Employee Creation ===")
    with get_db() as db:
        admin_role = db.query(Role).filter_by(name="Administrador").first()
        test_admin = db.query(User).filter_by(username="admin_test").first()
        if not test_admin:
            test_admin = User(
                username="admin_test",
                password_hash=hash_password("AdminPass123!"),
                full_name="Carlos Eduardo Master",
                role_id=admin_role.id,
                active=True
            )
            db.add(test_admin)
            db.commit()

        emp = db.query(Employee).filter_by(name="Lucas Tatuador").first()
        if not emp:
            emp = Employee(
                name="Lucas Tatuador",
                cpf="123.456.789-00",
                phone="(11) 98888-7777",
                role_name="Tatuador",
                specialty="Old School / Blackwork",
                default_commission_rate=55.0,
                active=True
            )
            db.add(emp)
            db.commit()
    print("User and Employee test passed.")

    print("\n=== TEST 4: Client & Stock Integration ===")
    with get_db() as db:
        cli = db.query(Client).filter_by(name="Maria Silva Cliente").first()
        if not cli:
            cli = Client(
                name="Maria Silva Cliente",
                cpf="321.654.987-11",
                phone="(11) 97777-6666",
                whatsapp="(11) 97777-6666",
                allergies_health_info="Sensibilidade a iodo",
                active=True
            )
            db.add(cli)
            db.commit()

        mat = db.query(Material).filter_by(name="Agulha 05RL Teste").first()
        if not mat:
            mat = Material(
                name="Agulha 05RL Teste",
                internal_code="MAT-TEST-01",
                category="Agulhas",
                quantity=50.0,
                unit="un",
                cost_price=3.50,
                min_stock=10.0,
                active=True
            )
            db.add(mat)
            db.commit()

        jewel = db.query(Jewelry).filter_by(name="Labret Titânio 8mm Teste").first()
        if not jewel:
            jewel = Jewelry(
                name="Labret Titânio 8mm Teste",
                sku="JOIA-TEST-01",
                category="Labret",
                material_type="Titânio ASTM F136",
                quantity=15,
                cost_price=25.0,
                sale_price=80.0,
                min_stock=5,
                active=True
            )
            db.add(jewel)
            db.commit()

    print("Client, Material and Jewelry test records created.")

    print("\n=== TEST 5: PDF Report Generation (ReportLab) ===")
    pdf_path = BASE_DIR / "data" / "teste_relatorio.pdf"
    generate_pdf_report(
        output_path=str(pdf_path),
        title="RELATÓRIO DE TESTE AUTOMATIZADO",
        subtitle="Verificação do gerador ReportLab do Tatoolog",
        headers=["Código", "Descrição", "Categoria", "Valor"],
        data=[
            ["001", "Tatuagem Fechamento Braço", "Tatuagem", "R$ 1.500,00"],
            ["002", "Perfuração Lóbulo Orelha", "Piercing", "R$ 90,00"],
            ["003", "Joia Labret Titânio", "Venda de Joia", "R$ 80,00"]
        ],
        summary_cards=[
            {"label": "Faturamento", "value": "R$ 1.670,00"},
            {"label": "Procedimentos", "value": "3"}
        ]
    )
    assert pdf_path.exists(), "PDF not generated"
    print(f"PDF Report generated successfully at {pdf_path}")

    print("\n=== TEST 6: Excel Report Generation (openpyxl) ===")
    xlsx_path = BASE_DIR / "data" / "teste_planilha.xlsx"
    generate_excel_report(
        output_path=str(xlsx_path),
        sheet_title="Financeiro",
        headers=["ID", "Tipo", "Categoria", "Valor", "Status"],
        data=[
            [1, "RECEITA", "Serviços de tatuagem", 1500.0, "PAGO"],
            [2, "RECEITA", "Serviços de piercing", 90.0, "PAGO"],
            [3, "DESPESA", "Compra de materiais", 350.0, "PAGO"]
        ]
    )
    assert xlsx_path.exists(), "Excel report not generated"
    print(f"Excel Report generated successfully at {xlsx_path}")

    print("\n=== TEST 7: Backup & Restore Manager ===")
    ok, bkp_file = BackupManager.create_backup()
    assert ok, f"Backup creation failed: {bkp_file}"
    print(f"Backup created: {bkp_file}")
    backups = BackupManager.list_backups()
    assert len(backups) > 0, "No backups found"
    print(f"Backups count: {len(backups)}")

    print("\n==========================================")
    print(" ALL TESTS COMPLETED SUCCESSFULLY WITH 0 ERRORS! ")
    print("==========================================")

if __name__ == "__main__":
    run_tests()

