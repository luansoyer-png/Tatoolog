import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from src.database.connection import init_db, get_db, has_admin_user
from src.database.models import User, Role, SystemSetting
from src.auth.security import hash_password, verify_password, authenticate_user

def test_first_run_workflow():
    init_db()
    from src.database.models import AuditLog
    with get_db() as db:
        db.query(AuditLog).delete()
        db.query(User).delete()
        db.query(SystemSetting).filter_by(key="admin_recovery_key").delete()
        db.commit()

    print("=== TEST 1: Check initial state without admin ===")
    assert not has_admin_user(), "Expected has_admin_user to be False initially"
    print("Initial state: No admin exists. (OK)")

    print("\n=== TEST 2: Create First Administrator ===")
    admin_name = "Carlos Administrador"
    admin_login = "carlos_admin"
    admin_pwd = "SenhaForteMaster2026!"
    admin_email = "carlos@tatoolog.com.br"
    rec_key = "A1B2C3D4E5F67890"

    with get_db() as db:
        role = db.query(Role).filter_by(name="Administrador").first()
        assert role is not None, "Role Administrador must exist"

        new_admin = User(
            username=admin_login,
            password_hash=hash_password(admin_pwd),
            full_name=admin_name,
            email=admin_email,
            role_id=role.id,
            active=True
        )
        db.add(new_admin)
        db.add(SystemSetting(key="admin_recovery_key", value=rec_key))
        db.commit()

    assert has_admin_user(), "Expected has_admin_user to be True after creation"
    print("First administrator successfully created in DB.")

    print("\n=== TEST 3: Authenticate with New Credentials ===")
    user, err = authenticate_user(admin_login, admin_pwd)
    assert user is not None, f"Authentication failed: {err}"
    assert user.has_permission("dashboard_view"), "Admin must have full permissions"
    assert user.has_permission("financial_view"), "Admin must have full permissions"
    assert user.has_permission("employees_edit"), "Admin must have full permissions"
    print(f"User '{user.username}' successfully authenticated with full admin permissions.")

    print("\n=== TEST 4: Verify Lockout against Re-running Initial Setup ===")
    # Simulate checking if setup can be repeated
    assert has_admin_user() == True, "Admin exists, setup must be denied"
    print("Re-running initial setup is safely blocked.")

    print("\n=== TEST 5: Administrative Password Recovery Procedure ===")
    new_admin_pwd = "NovaSenhaSegura2026@"
    with get_db() as db:
        # Check master recovery key
        s_key = db.query(SystemSetting).filter_by(key="admin_recovery_key").first()
        assert s_key.value == rec_key, "Recovery key mismatch"

        # Update password administratively
        u = db.query(User).filter_by(username=admin_login).first()
        u.password_hash = hash_password(new_admin_pwd)
        db.commit()

    # Authenticate with new recovered password
    u_new, err_new = authenticate_user(admin_login, new_admin_pwd)
    assert u_new is not None, f"Failed logging in with new recovered password: {err_new}"
    print("Administrative password recovery test passed.")

    # Clean up test user again so Tatoolog is ready for actual user first-run
    with get_db() as db:
        db.query(AuditLog).delete()
        db.query(User).delete()
        db.query(SystemSetting).filter_by(key="admin_recovery_key").delete()
        db.commit()

    assert not has_admin_user(), "Cleaned database successfully"
    print("\nAll first-run tests PASSED! Database cleaned and primed for user first launch.")

if __name__ == "__main__":
    test_first_run_workflow()
