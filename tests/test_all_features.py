import sys
import os
from pathlib import Path
from datetime import date, datetime

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from src.database.connection import init_db, get_db, has_admin_user
from src.database.models import User, Role, Client, Jewelry, Material, ServiceRecord, FinancialTransaction
from src.auth.security import hash_password, verify_password, authenticate_user
from src.auth.session import current_session
from src.backup.backup_manager import BackupManager
from src.ui.main_window import MainWindow


def test_full_application():
    print("=" * 70)
    print("VERIFICAÇÃO COMPLETA DE INTEGRAÇÃO DO SISTEMA — TATOOLOG")
    print("=" * 70)

    # 1. DB & Admin
    init_db()
    with get_db() as db:
        admin_role = db.query(Role).filter_by(name="Administrador").first()
        assert admin_role is not None
        admin = db.query(User).filter_by(username="admin").first()
        if not admin:
            admin = User(
                username="admin",
                password_hash=hash_password("Admin@1234"),
                full_name="Administrador do Sistema",
                role_id=admin_role.id,
                active=True
            )
            db.add(admin)
        else:
            admin.password_hash = hash_password("Admin@1234")
            admin.active = True
            admin.locked_until = None
            admin.failed_attempts = 0
        db.commit()

    assert has_admin_user() == True
    print("  ✓ [1/6] Banco de dados e conta de administrador verificados.")

    # 2. Authentication & Session
    auth_user, err = authenticate_user("admin", "Admin@1234")
    assert auth_user is not None and not err
    session = current_session()
    session.set_user(auth_user)
    assert session.is_authenticated() == True
    assert session.has_permission("dashboard_view") == True
    assert session.has_permission("birthdays_view") == True
    assert session.has_permission("clients_view") == True
    print("  ✓ [2/6] Autenticação bcrypt, permissões e sessão ativas.")

    # 3. Main Window Initialization
    win = MainWindow()
    assert win is not None
    assert win.stack.count() == len(win.modules)
    print(f"  ✓ [3/6] Janela principal instanciada com {win.stack.count()} módulos integrados.")

    # 4. Backup Engine
    success, backup_file = BackupManager.create_backup()
    assert success == True
    assert Path(backup_file).exists()
    print(f"  ✓ [4/6] Mecanismo de backup e segurança verificado: {Path(backup_file).name}.")

    # 5. Clean close
    win.close()
    session.clear()
    print("  ✓ [5/6] Sessão encerrada e recursos de interface liberados.")

    print("\n" + "=" * 70)
    print("INTEGRAÇÃO TOTAL VALIDADA COM SUCESSO!")
    print("=" * 70)


if __name__ == "__main__":
    test_full_application()
