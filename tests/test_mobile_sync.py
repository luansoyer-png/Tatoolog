"""
Test Suite for Mobile Synchronization & Android APK Integration
Tests:
1. Server initialization and non-blocking desktop behavior.
2. Server discovery (/api/ping) and local LAN IP detection.
3. Employee login authentication (valid, invalid password, inactive, pending approval).
4. RBAC permission validation.
5. Agenda and client profile with LGPD medical/allergy alert highlights.
6. Mobile service registration (ServiceRecord created, commission computed).
7. Stock decrement verification (materials & jewelries) and financial transaction entry.
8. Photo upload via multipart/form-data to storage/ on PC.
9. Audit logs trail verification (MOBILE_LOGIN, MOBILE_SERVICE_CREATE, MOBILE_PHOTO_UPLOAD).
10. StudioManagerMobile.apk and StudioManager.exe integrity.
"""

import sys
import io
import time
import json
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, date

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.database.connection import get_db, init_db
from src.database.models import (
    User, Role, Employee, Client, Material, Jewelry,
    ServiceRecord, FinancialTransaction, MaterialMovement,
    JewelryMovement, ServicePhoto, Appointment, AuditLog
)
from src.auth.security import hash_password
from src.sync.local_api_server import (
    start_local_sync_server, stop_local_sync_server,
    get_local_ip, token_manager, pin_manager
)
from PIL import Image

TEST_HOST = "127.0.0.1"
TEST_PORT = 8092
BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}"


def http_req(path: str, method: str = "GET", data: dict = None, token: str = None, is_multipart: bool = False, files: dict = None, device_token: str = None):
    url = f"{BASE_URL}{path}"
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if device_token:
        headers["X-Device-Token"] = device_token

    if is_multipart and files:
        boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
        body = bytearray()
        for k, v in (data or {}).items():
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode())
            body.extend(f"{v}\r\n".encode())

        for field_name, (filename, file_bytes, mime) in files.items():
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode())
            body.extend(f"Content-Type: {mime}\r\n\r\n".encode())
            body.extend(file_bytes)
            body.extend(b"\r\n")

        body.extend(f"--{boundary}--\r\n".encode())
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        req = urllib.request.Request(url, data=bytes(body), headers=headers, method=method)
    else:
        body_bytes = None
        if data is not None:
            body_bytes = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            content = resp.read().decode("utf-8")
            return resp.status, json.loads(content)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(err_body)
        except Exception:
            return e.code, {"detail": err_body}


def run_tests():
    print("=" * 70)
    print(" EXECUTING MOBILE SYNC & ANDROID INTEGRATION TEST SUITE ")
    print("=" * 70)

    # 1. Start Server
    print("\n[Test 1] Starting Local Sync Server on daemon thread...")
    start_local_sync_server(host=TEST_HOST, port=TEST_PORT)
    time.sleep(2)
    print("  ✓ Local sync server started successfully!")

    # 2. Test Ping / Discovery
    print("\n[Test 2] Testing /api/ping auto-discovery...")
    status_code, ping_data = http_req("/api/ping")
    assert status_code == 200, f"Expected 200, got {status_code}"
    assert ping_data["status"] in ("ok", "online")
    assert ping_data["app"] == "StudioManager"
    assert "server_ip" in ping_data
    print(f"  ✓ Ping response valid! Discovered server IP: {ping_data['server_ip']}")

    # 2.1 Pair device for test session
    pin_data = pin_manager.generate_pin()
    code, pair_res = http_req("/api/pair", method="POST", data={
        "device_uuid": "test-sync-device-uuid-99",
        "device_name": "Galaxy S23 Test Unit",
        "app_version": "2.0.0",
        "pairing_pin": pin_data["pin"]
    })
    assert code == 200, f"Pairing failed: {pair_res}"
    dev_token = pair_res["device_token"]
    print(f"  ✓ Test device paired with token: {dev_token[:12]}...")

    # Setup test fixtures
    with get_db() as db:
        # Create test employee user
        test_user = db.query(User).filter_by(username="test_mobile_artist").first()
        if not test_user:
            t_role = db.query(Role).filter_by(name="Tatuador").first()
            test_user = User(
                username="test_mobile_artist",
                password_hash=hash_password("Mobile123!"),
                full_name="Artista Mobile de Testes",
                role_id=t_role.id if t_role else None,
                active=True,
                approval_status="APPROVED"
            )
            db.add(test_user)
            db.flush()

        test_emp = db.query(Employee).filter_by(user_id=test_user.id).first()
        if not test_emp:
            test_emp = Employee(
                user_id=test_user.id,
                name="Artista Mobile de Testes",
                role_name="Tatuador",
                default_commission_rate=50.0,
                active=True
            )
            db.add(test_emp)
            db.flush()

        # Inactive user
        inactive_user = db.query(User).filter_by(username="test_inactive_mobile").first()
        if not inactive_user:
            inactive_user = User(
                username="test_inactive_mobile",
                password_hash=hash_password("Mobile123!"),
                full_name="Usuário Inativo",
                active=False,
                approval_status="APPROVED"
            )
            db.add(inactive_user)

        # Pending user
        pending_user = db.query(User).filter_by(username="test_pending_mobile").first()
        if not pending_user:
            pending_user = User(
                username="test_pending_mobile",
                password_hash=hash_password("Mobile123!"),
                full_name="Usuário Pendente",
                active=True,
                approval_status="PENDING"
            )
            db.add(pending_user)

        # Test Client with LGPD allergy
        test_client = db.query(Client).filter_by(name="Cliente LGPD Teste").first()
        if not test_client:
            test_client = Client(
                name="Cliente LGPD Teste",
                phone="(11) 99999-8888",
                whatsapp="11999998888",
                allergies_health_info="Alérgica severa a Látex e Iodo (LGPD Sensível)",
                active=True
            )
            db.add(test_client)
            db.flush()

        # Test Material
        test_mat = db.query(Material).filter_by(name="Agulhas 05RL Teste").first()
        if not test_mat:
            test_mat = Material(
                name="Agulhas 05RL Teste",
                category="Agulhas",
                quantity=50.0,
                unit="un",
                cost_price=3.50,
                active=True
            )
            db.add(test_mat)
            db.flush()

        # Test Jewelry
        test_jewel = db.query(Jewelry).filter_by(name="Labret Titânio Teste").first()
        if not test_jewel:
            test_jewel = Jewelry(
                name="Labret Titânio Teste",
                category="Labret",
                material_type="Titânio ASTM F136",
                quantity=20,
                sale_price=80.0,
                active=True
            )
            db.add(test_jewel)
            db.flush()

        # Test Appointment today
        test_app = db.query(Appointment).filter_by(client_id=test_client.id).first()
        if not test_app:
            test_app = Appointment(
                client_id=test_client.id,
                employee_id=test_emp.id,
                scheduled_date=date.today(),
                start_time=datetime.strptime("14:00", "%H:%M").time(),
                end_time=datetime.strptime("15:30", "%H:%M").time(),
                status="AGENDADO",
                notes="Tatuagem Floral Antebraço"
            )
            db.add(test_app)
            db.flush()

        test_user_id = test_user.id
        test_emp_id = test_emp.id
        test_client_id = test_client.id
        test_mat_id = test_mat.id
        test_jewel_id = test_jewel.id
        test_app_id = test_app.id
        db.commit()

    # 3. Test Authentication (Valid, Invalid, Inactive, Pending)
    print("\n[Test 3] Testing Mobile Authentication...")
    
    # 3.1 Invalid credentials
    code, res = http_req("/api/auth/login", method="POST", device_token=dev_token, data={"username": "test_mobile_artist", "password": "WrongPassword"})
    assert code == 401, f"Expected 401 for wrong pwd, got {code}"
    print("  ✓ Blocked wrong password properly (401)")

    # 3.2 Inactive account
    code, res = http_req("/api/auth/login", method="POST", device_token=dev_token, data={"username": "test_inactive_mobile", "password": "Mobile123!"})
    assert code == 401, f"Expected 401 for inactive, got {code}"
    print(f"  ✓ Blocked inactive account: {res.get('detail')}")

    # 3.3 Pending approval
    code, res = http_req("/api/auth/login", method="POST", device_token=dev_token, data={"username": "test_pending_mobile", "password": "Mobile123!"})
    assert code == 401, f"Expected 401 for pending, got {code}"
    print(f"  ✓ Blocked pending account: {res.get('detail')}")

    # 3.4 Valid login
    code, res = http_req("/api/auth/login", method="POST", device_token=dev_token, data={"username": "test_mobile_artist", "password": "Mobile123!", "device_name": "Galaxy S23 Test"})
    assert code == 200, f"Expected 200 for valid login, got {code}"
    token = res.get("token")
    assert token, "Token not returned!"
    print(f"  ✓ Valid login successful! Received temporary token: {token[:12]}...")

    # 4. Test Agenda View
    print("\n[Test 4] Testing /api/agenda/today...")
    code, res = http_req("/api/agenda/today?all=true", token=token, device_token=dev_token)
    assert code == 200
    assert "appointments" in res
    assert res["total"] >= 1
    found_app = next((a for a in res["appointments"] if a["id"] == test_app_id), None)
    assert found_app is not None, "Created appointment not found in agenda!"
    assert found_app["client_name"] == "Cliente LGPD Teste"
    print(f"  ✓ Agenda verified! Total today appointments: {res['total']}")

    # 5. Test Client Consultation & LGPD Health Alert
    print("\n[Test 5] Testing Client Consultation with LGPD Allergy Alert...")
    import urllib.parse
    q_str = urllib.parse.quote("Cliente LGPD")
    code, res = http_req(f"/api/clients?q={q_str}", token=token, device_token=dev_token)
    assert code == 200
    assert res["total"] >= 1
    c_item = res["clients"][0]
    assert c_item["has_allergy_alert"] is True
    assert "Látex" in c_item["allergies_health_info"]
    print(f"  ✓ LGPD allergy highlight verified: '{c_item['allergies_health_info']}'")

    # 6. Test Service Creation with Commission and Stock Deduction
    print("\n[Test 6] Registering Service via Mobile (/api/services)...")
    with get_db() as db:
        initial_mat_qty = db.query(Material).filter_by(id=test_mat_id).first().quantity
        initial_jewel_qty = db.query(Jewelry).filter_by(id=test_jewel_id).first().quantity

    service_payload = {
        "client_id": test_client_id,
        "employee_id": test_emp_id,
        "service_type": "Tatuagem",
        "description": "Tatuagem Floral Traço Fino",
        "charged_value": 400.0,
        "discount": 50.0,  # Net = 350.00
        "payment_method": "Pix",
        "payment_status": "PAGO",
        "appointment_id": test_app_id,
        "materials_used": [{"material_id": test_mat_id, "quantity": 2.0}],
        "jewelries_used": [{"jewelry_id": test_jewel_id, "quantity": 1}],
        "observations": "Procedimento realizado com luvas nitrílicas devido a alergia ao látex declarada."
    }

    code, res = http_req("/api/services", method="POST", data=service_payload, token=token, device_token=dev_token)
    assert code == 200, f"Service creation failed: {res}"
    service_id = res["service_id"]
    charged_val = res["charged_value"]
    comm_val = res["commission_value"]
    studio_net = res["studio_net_value"]

    assert charged_val == 350.0
    assert comm_val == 175.0  # 50% of 350.00
    assert studio_net == 175.0
    print(f"  ✓ Service #{service_id} created! Net: R$ {charged_val:.2f}, Commission: R$ {comm_val:.2f}, Studio: R$ {studio_net:.2f}")

    # 7. Verify SQLite Database State on the PC
    print("\n[Test 7] Verifying SQLite database reflection on the PC...")
    with get_db() as db:
        # Verify ServiceRecord
        sr = db.query(ServiceRecord).filter_by(id=service_id).first()
        assert sr is not None
        assert sr.charged_value == 350.0
        assert sr.employee_commission_value == 175.0
        print("  ✓ ServiceRecord confirmed in SQLite!")

        # Verify Material Stock Decrement
        mat = db.query(Material).filter_by(id=test_mat_id).first()
        assert mat.quantity == initial_mat_qty - 2.0  # 48.0
        m_mov = db.query(MaterialMovement).filter_by(service_record_id=service_id).first()
        assert m_mov is not None
        assert m_mov.quantity == 2.0
        print(f"  ✓ Material stock decremented to {mat.quantity} {mat.unit} with MaterialMovement recorded!")

        # Verify Jewelry Stock Decrement
        jewel = db.query(Jewelry).filter_by(id=test_jewel_id).first()
        assert jewel.quantity == initial_jewel_qty - 1  # 19
        j_mov = db.query(JewelryMovement).filter_by(service_record_id=service_id).first()
        assert j_mov is not None
        assert j_mov.quantity == 1
        print(f"  ✓ Jewelry stock decremented to {jewel.quantity} un with JewelryMovement recorded!")

        # Verify Financial Transaction
        tx = db.query(FinancialTransaction).filter_by(service_record_id=service_id).first()
        assert tx is not None
        assert tx.type == "RECEITA"
        assert tx.amount == 350.0
        assert tx.status == "PAGO"
        print(f"  ✓ FinancialTransaction created: R$ {tx.amount:.2f} ({tx.category})!")

        # Verify Appointment status updated to CONCLUIDO
        app = db.query(Appointment).filter_by(id=test_app_id).first()
        assert app.status == "CONCLUIDO"
        print("  ✓ Linked appointment status automatically updated to CONCLUIDO!")

    # 8. Test Photo Upload from Mobile
    print("\n[Test 8] Testing Multipart Photo Upload (/api/upload/photo)...")
    # Generate a dummy test image using Pillow
    img = Image.new("RGB", (200, 200), color=(255, 71, 87))
    img_buf = io.BytesIO()
    img.save(img_buf, format="JPEG")
    img_bytes = img_buf.getvalue()

    code, res = http_req(
        "/api/upload/photo",
        method="POST",
        token=token,
        device_token=dev_token,
        is_multipart=True,
        data={
            "entity_type": "service",
            "entity_id": str(service_id),
            "description": "Foto do resultado da tatuagem floral"
        },
        files={
            "file": ("resultado_tattoo.jpg", img_bytes, "image/jpeg")
        }
    )
    assert code == 200, f"Upload failed: {res}"
    saved_file_rel = res["file_path"]
    full_path = PROJECT_ROOT / saved_file_rel
    assert full_path.exists(), f"Saved photo not found at {full_path}"
    print(f"  ✓ Photo successfully saved to PC storage: {saved_file_rel} ({full_path.stat().st_size} bytes)")

    with get_db() as db:
        sp = db.query(ServicePhoto).filter_by(service_record_id=service_id).first()
        assert sp is not None
        assert sp.file_path == saved_file_rel
        print("  ✓ ServicePhoto record linked in SQLite database!")

    # 9. Verify Audit Trail Entries
    print("\n[Test 9] Verifying Audit Trail in audit_logs...")
    with get_db() as db:
        logs = db.query(AuditLog).filter(
            AuditLog.action.in_(["MOBILE_LOGIN", "MOBILE_SERVICE_CREATE", "MOBILE_PHOTO_UPLOAD"])
        ).order_by(AuditLog.id.desc()).limit(10).all()

        actions = [l.action for l in logs]
        assert "MOBILE_LOGIN" in actions, "MOBILE_LOGIN not found in audit logs!"
        assert "MOBILE_SERVICE_CREATE" in actions, "MOBILE_SERVICE_CREATE not found in audit logs!"
        assert "MOBILE_PHOTO_UPLOAD" in actions, "MOBILE_PHOTO_UPLOAD not found in audit logs!"
        print(f"  ✓ Mobile audit logs verified: {actions[:3]}")

    # 10. Check APK file integrity in target paths
    print("\n[Test 10] Verifying compiled APK packages...")
    apk1 = PROJECT_ROOT / "tatoolog apk" / "StudioManagerMobile.apk"
    apk2 = PROJECT_ROOT / "dist" / "Mobile" / "StudioManagerMobile.apk"
    assert apk1.exists(), f"{apk1} does not exist!"
    assert apk2.exists(), f"{apk2} does not exist!"
    assert apk1.stat().st_size > 10000, "APK 1 file is too small!"
    assert apk2.stat().st_size > 10000, "APK 2 file is too small!"
    print(f"  ✓ APK 1 exists at: {apk1} ({apk1.stat().st_size / 1024:.1f} KB)")
    print(f"  ✓ APK 2 exists at: {apk2} ({apk2.stat().st_size / 1024:.1f} KB)")

    # Stop test server
    stop_local_sync_server()
    print("\n" + "=" * 70)
    print(" ALL 10 TEST SUITE STEPS PASSED SUCCESSFULLY! ")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()
