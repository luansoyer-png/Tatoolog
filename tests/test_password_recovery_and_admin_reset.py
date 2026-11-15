import sys
import os
import shutil
from pathlib import Path
from datetime import datetime, timedelta

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from src.database.connection import init_db, get_db, has_admin_user
from src.database.models import User, Role, Employee, Client, Jewelry, PasswordResetCode, SystemSetting
from src.auth.security import hash_password, authenticate_user
from src.auth.recovery_service import (
    request_password_recovery, verify_recovery_code, complete_password_reset, _hash_code
)
from src.utils.email_sender import get_smtp_config, test_smtp_settings
from src.backup.backup_manager import BackupManager
from scripts.reset_admin_accounts import perform_admin_reset


def run_full_suite():
    print("=" * 70)
    print("BATERIA DE TESTES — RECUPERAÇÃO DE SENHA E RESET DE ADMINISTRADORES")
    print("=" * 70)

    init_db()

    # Pre-record commercial counts
    with get_db() as db:
        initial_client_count = db.query(Client).count()
        initial_jewelry_count = db.query(Jewelry).count()

    # Create a test employee user with email
    test_user_email = "artista.teste@studiomanager.com"
    test_user_login = f"artista_{datetime.now().strftime('%H%M%S')}"

    with get_db() as db:
        tatuador_role = db.query(Role).filter_by(name="Tatuador").first()
        u = User(
            username=test_user_login,
            password_hash=hash_password("SenhaAntiga@123"),
            full_name="Artista de Tatuagem Teste",
            email=test_user_email,
            role_id=tatuador_role.id if tatuador_role else 1,
            active=True,
            approval_status="APPROVED"
        )
        db.add(u)
        db.commit()
        test_uid = u.id

    # -------------------------------------------------------------
    # ITEM 1: Solicitação de recuperação de senha
    # -------------------------------------------------------------
    print("\n[TEST 1] Solicitação de recuperação de senha por e-mail...")
    ok, msg = request_password_recovery(test_user_email)
    assert ok == True
    assert "código de verificação" in msg
    print("  ✓ Teste 1 OK: Solicitação aceita com mensagem genérica anti-enumeração.")

    # -------------------------------------------------------------
    # ITEM 2: Envio / Teste de configuração SMTP
    # -------------------------------------------------------------
    print("\n[TEST 2] Verificação da rotina e teste de envio SMTP...")
    # Test validation with missing server
    ok_test, err_test = test_smtp_settings("", 587, "", "", True, False, "dest@teste.com")
    assert ok_test == False and "obrigatórios" in err_test
    print("  ✓ Teste 2 OK: Validação e rotina SMTP estruturadas.")

    # -------------------------------------------------------------
    # ITEM 3: Código correto
    # -------------------------------------------------------------
    print("\n[TEST 3] Validação de código correto...")
    with get_db() as db:
        rec = db.query(PasswordResetCode).filter_by(user_id=test_uid, used=False).order_by(PasswordResetCode.id.desc()).first()
        assert rec is not None
        # We can simulate the exact 6-digit code for testing:
        dummy_code = "654321"
        rec.code_hash = _hash_code(dummy_code, test_uid)
        db.commit()

    ok_v, msg_v, code_id = verify_recovery_code(test_user_email, dummy_code)
    assert ok_v == True and code_id is not None
    print(f"  ✓ Teste 3 OK: Código de 6 dígitos validado com sucesso (ID da sessão: {code_id}).")

    # -------------------------------------------------------------
    # ITEM 4: Código incorreto
    # -------------------------------------------------------------
    print("\n[TEST 4] Validação de código incorreto...")
    ok_bad, msg_bad, _ = verify_recovery_code(test_user_email, "999999")
    assert ok_bad == False
    assert "incorreto" in msg_bad
    print(f"  ✓ Teste 4 OK: Código incorreto rejeitado ({msg_bad}).")

    # -------------------------------------------------------------
    # ITEM 5: Código expirado
    # -------------------------------------------------------------
    print("\n[TEST 5] Validação de código expirado (> 10 minutos)...")
    with get_db() as db:
        rec_exp = db.query(PasswordResetCode).filter_by(user_id=test_uid, used=False).first()
        if rec_exp:
            rec_exp.expires_at = datetime.now() - timedelta(minutes=1)
            db.commit()

    ok_exp, msg_exp, _ = verify_recovery_code(test_user_email, dummy_code)
    assert ok_exp == False
    assert "expirou" in msg_exp
    print(f"  ✓ Teste 5 OK: Código expirado rejeitado ({msg_exp}).")

    # -------------------------------------------------------------
    # ITEM 6: Código utilizado anteriormente
    # -------------------------------------------------------------
    print("\n[TEST 6] Validação de código já utilizado...")
    with get_db() as db:
        rec_used = PasswordResetCode(
            user_id=test_uid,
            email=test_user_email,
            code_hash=_hash_code("111222", test_uid),
            expires_at=datetime.now() + timedelta(minutes=10),
            used=True,
            created_at=datetime.now()
        )
        db.add(rec_used)
        db.commit()

    ok_u, msg_u, _ = verify_recovery_code(test_user_email, "111222")
    assert ok_u == False
    print("  ✓ Teste 6 OK: Código já utilizado não é aceito.")

    # -------------------------------------------------------------
    # ITEM 7: Solicitação de novo código (invalidação do anterior)
    # -------------------------------------------------------------
    print("\n[TEST 7] Solicitação de novo código e invalidação automática dos anteriores...")
    # Clear cooldown for test
    with get_db() as db:
        db.query(PasswordResetCode).filter_by(user_id=test_uid).update({"created_at": datetime.now() - timedelta(minutes=5)})
        db.commit()

    ok_req2, _ = request_password_recovery(test_user_email)
    assert ok_req2 == True
    with get_db() as db:
        active_codes = db.query(PasswordResetCode).filter_by(user_id=test_uid, used=False).all()
        assert len(active_codes) == 1, f"Deve haver exatamente 1 código ativo, encontrados: {len(active_codes)}"
    print("  ✓ Teste 7 OK: Novo código gerado e códigos anteriores invalidados.")

    # -------------------------------------------------------------
    # ITEM 8: Bloqueio após excesso de tentativas incorretas
    # -------------------------------------------------------------
    print("\n[TEST 8] Bloqueio de código após 5 tentativas incorretas...")
    with get_db() as db:
        current_active = db.query(PasswordResetCode).filter_by(user_id=test_uid, used=False).first()
        current_active.code_hash = _hash_code("123456", test_uid)
        current_active.attempts = 4
        db.commit()

    # 5th failed attempt
    verify_recovery_code(test_user_email, "000000")
    # 6th attempt -> must be locked
    ok_lock, msg_lock, _ = verify_recovery_code(test_user_email, "123456")
    assert ok_lock == False
    assert "excesso" in msg_lock.lower() or "invalidado" in msg_lock.lower()
    print("  ✓ Teste 8 OK: Código bloqueado e invalidado por excesso de tentativas.")

    # -------------------------------------------------------------
    # ITEM 9: Criação de nova senha
    # -------------------------------------------------------------
    print("\n[TEST 9] Redefinição com nova senha...")
    valid_code = "889900"
    with get_db() as db:
        clean_code = PasswordResetCode(
            user_id=test_uid,
            email=test_user_email,
            code_hash=_hash_code(valid_code, test_uid),
            expires_at=datetime.now() + timedelta(minutes=10),
            used=False,
            created_at=datetime.now()
        )
        db.add(clean_code)
        db.commit()
        clean_code_id = clean_code.id

    ok_val, _, v_id = verify_recovery_code(test_user_email, valid_code)
    assert ok_val == True

    ok_reset, msg_reset = complete_password_reset(v_id, "NovaSenhaForte@2026", "NovaSenhaForte@2026")
    assert ok_reset == True
    print(f"  ✓ Teste 9 OK: Nova senha cadastrada e salva com hash seguro ({msg_reset}).")

    # -------------------------------------------------------------
    # ITEM 10: Login com a nova senha
    # -------------------------------------------------------------
    print("\n[TEST 10] Autenticação com as novas credenciais...")
    user_auth, err_auth = authenticate_user(test_user_login, "NovaSenhaForte@2026")
    assert user_auth is not None and not err_auth
    assert user_auth.username == test_user_login
    print(f"  ✓ Teste 10 OK: Usuário '{test_user_login}' autenticado com sucesso utilizando a nova senha.")

    # -------------------------------------------------------------
    # ITEM 11: Backup antes do reset de administradores
    # -------------------------------------------------------------
    print("\n[TEST 11] Verificação de backup preventivo antes do reset...")
    ok_bkp, bkp_path = BackupManager.create_backup()
    assert ok_bkp == True and Path(bkp_path).exists()
    print(f"  ✓ Teste 11 OK: Backup de segurança verificado: {Path(bkp_path).name}.")

    # -------------------------------------------------------------
    # ITEM 12: Remoção das contas administrativas antigas
    # -------------------------------------------------------------
    print("\n[TEST 12] Execução do reset de administradores antigos...")
    perform_admin_reset()
    assert has_admin_user() == False, "Falha: Administrador ainda existe após reset!"
    print("  ✓ Teste 12 OK: Contas administrativas antigas removidas. has_admin_user() = False.")

    # -------------------------------------------------------------
    # ITEM 13: Criação do novo administrador
    # -------------------------------------------------------------
    print("\n[TEST 13] Criação de novo administrador sem senha/login padrão...")
    new_admin_login = f"superadmin_{datetime.now().strftime('%H%M%S')}"
    new_admin_email = "novo.admin@studiomanager.com"
    new_admin_pwd = "AdminNovoForte@2026"

    with get_db() as db:
        admin_role = db.query(Role).filter_by(name="Administrador").first()
        new_adm = User(
            username=new_admin_login,
            password_hash=hash_password(new_admin_pwd),
            full_name="Novo Administrador Geral",
            email=new_admin_email,
            role_id=admin_role.id,
            active=True,
            approval_status="APPROVED",
            requested_role="Administrador"
        )
        db.add(new_adm)
        db.commit()
        new_adm_id = new_adm.id

    assert has_admin_user() == True
    print(f"  ✓ Teste 13 OK: Novo administrador '{new_admin_login}' criado com e-mail '{new_admin_email}'.")

    # -------------------------------------------------------------
    # ITEM 14: Login do novo administrador
    # -------------------------------------------------------------
    print("\n[TEST 14] Login do novo administrador...")
    adm_auth, adm_err = authenticate_user(new_admin_login, new_admin_pwd)
    assert adm_auth is not None and not adm_err
    assert adm_auth.role.name == "Administrador"
    assert adm_auth.has_permission("settings_manage") == True
    print(f"  ✓ Teste 14 OK: Novo administrador autenticado com todas as permissões.")

    # -------------------------------------------------------------
    # ITEM 15: Recuperação de senha do novo administrador
    # -------------------------------------------------------------
    print("\n[TEST 15] Recuperação de senha do novo administrador por e-mail...")
    ok_adm_rec, _ = request_password_recovery(new_admin_email)
    assert ok_adm_rec == True

    with get_db() as db:
        adm_code_rec = db.query(PasswordResetCode).filter_by(user_id=new_adm_id, used=False).order_by(PasswordResetCode.id.desc()).first()
        assert adm_code_rec is not None
        code_str = "554433"
        adm_code_rec.code_hash = _hash_code(code_str, new_adm_id)
        db.commit()

    ok_v_adm, _, adm_cid = verify_recovery_code(new_admin_email, code_str)
    assert ok_v_adm == True

    ok_r_adm, _ = complete_password_reset(adm_cid, "SenhaDefinitiva@999", "SenhaDefinitiva@999")
    assert ok_r_adm == True

    adm_reauth, _ = authenticate_user(new_admin_login, "SenhaDefinitiva@999")
    assert adm_reauth is not None
    assert adm_reauth.role.name == "Administrador"
    print("  ✓ Teste 15 OK: Recuperação por e-mail do novo administrador testada e aprovada!")

    # -------------------------------------------------------------
    # ITEM 16: Preservação dos dados comerciais
    # -------------------------------------------------------------
    print("\n[TEST 16] Verificação de integridade dos dados comerciais...")
    with get_db() as db:
        final_client_count = db.query(Client).count()
        final_jewelry_count = db.query(Jewelry).count()
        assert final_client_count == initial_client_count, f"Inconsistência de clientes: {final_client_count} != {initial_client_count}"
        assert final_jewelry_count == initial_jewelry_count, f"Inconsistência de joias: {final_jewelry_count} != {initial_jewelry_count}"
    print(f"  ✓ Teste 16 OK: 100% dos dados comerciais preservados ({final_client_count} clientes, {final_jewelry_count} joias).")

    print("\n" + "=" * 70)
    print("TODOS OS 16 ITENS DE TESTE FORAM APROVADOS COM 100% DE SUCESSO!")
    print("=" * 70)


if __name__ == "__main__":
    run_full_suite()

