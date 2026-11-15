import sys
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.database.connection import get_db, has_admin_user
from src.database.models import (
    User, Role, Employee, SystemSetting, AuditLog,
    Client, Jewelry, Material, ServiceRecord, FinancialTransaction, PasswordResetCode
)
from src.backup.backup_manager import BackupManager


def perform_admin_reset():
    print("=" * 70)
    print("RESET DE CONTAS ADMINISTRATIVAS — STUDIO MANAGER")
    print("=" * 70)

    # 1. Verify / Create Safety Backup
    print("\n[1/5] Gerando backup preventivo de segurança antes do reset...")
    ok, bkp_file = BackupManager.create_backup()
    assert ok, f"Falha ao gerar backup: {bkp_file}"
    print(f"  ✓ Backup completo gerado com sucesso: {bkp_file}")

    # Copy snapshot
    snap_path = Path(ROOT_DIR) / "data" / "backups" / "safety_pre_admin_reset.db"
    shutil.copy2(Path(ROOT_DIR) / "data" / "tatoolog.db", snap_path)
    print(f"  ✓ Snapshot direto do banco preservado em: {snap_path}")

    # 2. Identify Admin Accounts
    with get_db() as db:
        admin_role = db.query(Role).filter_by(name="Administrador").first()
        if not admin_role:
            print("  ❌ Perfil de Administrador não encontrado.")
            return

        admin_users = db.query(User).filter_by(role_id=admin_role.id).all()
        print(f"\n[2/5] Contas administrativas identificadas para remoção: {len(admin_users)}")
        for u in admin_users:
            print(f"  • ID {u.id}: Login: '{u.username}' | Nome: '{u.full_name}' | E-mail: '{u.email}'")

        if not admin_users:
            print("  ℹ️ Nenhuma conta de administrador cadastrada no momento.")
            return

        # 3. Safe Removal of Administrative Accounts & Master Keys
        print("\n[3/5] Executando remoção segura das contas administrativas e chaves mestras antigas...")
        for u in admin_users:
            # Delete reset codes
            db.query(PasswordResetCode).filter_by(user_id=u.id).delete()
            # Unlink audit logs
            db.query(AuditLog).filter(AuditLog.user_id == u.id).update({"user_id": None})
            # Remove linked employee if marked Administrator
            emp = db.query(Employee).filter_by(user_id=u.id).first()
            if emp:
                db.delete(emp)
            db.delete(u)

        # Remove master recovery key from SystemSetting
        db.query(SystemSetting).filter(SystemSetting.key.in_(["admin_recovery_key"])).delete(synchronize_session=False)

        db.commit()
        print("  ✓ Contas administrativas, credenciais e chaves mestras antigas removidas com sucesso.")

        # 4. Verify Commercial Data Integrity
        print("\n[4/5] Verificando integridade absoluta dos dados comerciais...")
        cli_cnt = db.query(Client).count()
        emp_cnt = db.query(Employee).count()
        jew_cnt = db.query(Jewelry).count()
        mat_cnt = db.query(Material).count()
        print(f"  ✓ Clientes preservados: {cli_cnt}")
        print(f"  ✓ Funcionários comuns preservados: {emp_cnt}")
        print(f"  ✓ Joias preservadas: {jew_cnt}")
        print(f"  ✓ Materiais preservados: {mat_cnt}")

    # 5. Check System State
    is_admin_present = has_admin_user()
    print(f"\n[5/5] Estado do ambiente administrativo: has_admin_user() = {is_admin_present}")
    assert not is_admin_present, "Erro: Administrador ainda presente após reset"

    print("\n" + "=" * 70)
    print("RESET CONCLUÍDO COM SUCESSO!")
    print("Na próxima inicialização, o sistema apresentará a tela de Configuração Inicial")
    print("para criação das novas credenciais do administrador com e-mail de recuperação.")
    print("=" * 70)


if __name__ == "__main__":
    perform_admin_reset()
