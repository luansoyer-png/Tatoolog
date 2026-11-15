import sys
from pathlib import Path
from datetime import datetime

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from src.database.connection import init_db, get_db
from src.database.models import User, Role, Employee
from src.auth.security import hash_password, authenticate_user
from src.ui.dialogs.login_dialog import LoginDialog
from src.ui.dialogs.register_dialog import RegisterUserDialog
from src.ui.dialogs.registration_requests_dialog import RegistrationRequestsDialog


def run_registration_tests():
    print("=" * 70)
    print("TESTE DE ATUALIZAÇÃO DA TELA DE LOGIN — NOVO CADASTRO DE USUÁRIO")
    print("=" * 70)

    init_db()

    # 1. Test Login Dialog has "Criar novo cadastro" button
    login_dlg = LoginDialog()
    assert hasattr(login_dlg, "btn_register"), "Botão 'btn_register' não encontrado no LoginDialog"
    assert "Criar novo cadastro" in login_dlg.btn_register.text()
    print("  ✓ [1/8] Botão 'Criar novo cadastro' presente e visível na tela de login.")
    login_dlg.close()

    # 2. Test RegisterUserDialog role choices: MUST NOT contain Administrator
    reg_dlg = RegisterUserDialog()
    role_names = [reg_dlg.cb_role.itemText(i).strip().lower() for i in range(reg_dlg.cb_role.count())]
    assert "administrador" not in role_names, "FALHA GRAVE DE SEGURANÇA: Administrador disponível no cadastro de usuário!"
    assert len(role_names) > 0, "Nenhum cargo disponível para seleção"
    print(f"  ✓ [2/8] Cargos autorizados validados ({len(role_names)} disponíveis). Cargo 'Administrador' bloqueado com segurança.")
    reg_dlg.close()

    # Clean previous test users if any
    test_user_login = f"tatuador_{datetime.now().strftime('%H%M%S')}"
    with get_db() as db:
        old = db.query(User).filter_by(username=test_user_login).first()
        if old:
            db.delete(old)
            db.commit()

    # 3. Simulate Registration of a New User
    with get_db() as db:
        piercer_role = db.query(Role).filter_by(name="Piercer").first() or db.query(Role).filter_by(name="Tatuador").first()
        u = User(
            username=test_user_login,
            password_hash=hash_password("Segredo@123"),
            full_name="Carlos Eduardo Piercer",
            email="carlos@piercingstudio.com",
            role_id=piercer_role.id if piercer_role else None,
            active=False,
            approval_status="PENDING",
            requested_role=piercer_role.name if piercer_role else "Piercer"
        )
        db.add(u)
        db.flush()

        emp = Employee(
            user_id=u.id,
            name=u.full_name,
            email=u.email,
            role_name=u.requested_role,
            active=False
        )
        db.add(emp)
        db.commit()
        test_uid = u.id

    print(f"  ✓ [3/8] Novo usuário '{test_user_login}' gravado com status PENDING e active=False.")

    # 4. Attempt login BEFORE approval -> MUST BE BLOCKED
    auth_user, err = authenticate_user(test_user_login, "Segredo@123")
    assert auth_user is None, "FALHA: Usuário pendente conseguiu autenticar!"
    assert "aguardando a aprovação do administrador" in err, f"Mensagem incorreta de bloqueio: '{err}'"
    print(f"  ✓ [4/8] Tentativa de login bloqueada antes da aprovação: '{err}'")

    # 5. Check Registration Requests Dialog lists the pending request
    req_dlg = RegistrationRequestsDialog()
    found_in_table = False
    for r in range(req_dlg.tbl_requests.rowCount()):
        if req_dlg.tbl_requests.item(r, 3).text() == test_user_login:
            status_text = req_dlg.tbl_requests.item(r, 6).text()
            assert "PENDENTE" in status_text
            found_in_table = True
            break
    assert found_in_table, f"Usuário '{test_user_login}' não listado na tabela de solicitações de cadastro"
    print("  ✓ [5/8] Solicitação listada corretamente no painel administrativo com status PENDENTE.")
    req_dlg.close()

    # 6. Test Rejection Flow
    with get_db() as db:
        user_to_reject = db.query(User).filter_by(id=test_uid).first()
        user_to_reject.approval_status = "REJECTED"
        user_to_reject.active = False
        db.commit()

    auth_rej, err_rej = authenticate_user(test_user_login, "Segredo@123")
    assert auth_rej is None
    assert "rejeitada" in err_rej
    print(f"  ✓ [6/8] Fluxo de rejeição validado: '{err_rej}'")

    # 7. Test Approval Flow
    with get_db() as db:
        user_to_approve = db.query(User).filter_by(id=test_uid).first()
        user_to_approve.approval_status = "APPROVED"
        user_to_approve.active = True
        if user_to_approve.employee:
            user_to_approve.employee.active = True
        db.commit()

    auth_app, err_app = authenticate_user(test_user_login, "Segredo@123")
    assert auth_app is not None and not err_app
    assert auth_app.username == test_user_login
    print(f"  ✓ [7/8] Fluxo de aprovação validado: Usuário '{test_user_login}' agora autentica com sucesso!")

    # 8. Check Admin Account Preservation
    with get_db() as db:
        admin_user = db.query(User).filter_by(username="admin").first()
        assert admin_user is not None
        assert admin_user.active == True
        assert admin_user.role.name == "Administrador"
    print("  ✓ [8/8] Conta de administrador principal preservada 100% intacta.")

    print("\n" + "=" * 70)
    print("TODAS AS 8 ETAPAS DO NOVO CADASTRO FORAM TESTADAS E APROVADAS COM SUCESSO!")
    print("=" * 70)


if __name__ == "__main__":
    run_registration_tests()

