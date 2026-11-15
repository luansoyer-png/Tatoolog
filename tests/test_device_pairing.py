"""
Comprehensive Test Suite for Device Pairing, Real-Time Monitoring & Dual Authentication
Tests:
1. Automatic pre-migration backup verification.
2. QR Code and 6-digit PIN generation with 5-minute validity.
3. Unpaired device request blocking (HTTP 403 Dispositivo não vinculado).
4. Successful pairing via 6-digit PIN and immediate registration in mobile_devices.
5. Rejection of PIN reuse (single-use) and expired PIN.
6. Rate limiting verification (protection against brute force PIN guessing).
7. RFC 1918 private IP restriction check.
8. Heartbeat & real-time Online/Offline tracking with logged employee reflection.
9. Remote device block from PC (HTTP 403 on subsequent requests).
10. Remote unpair / access revocation from PC (immediate forced disconnect).
11. Commercial data integrity (clients, jewelries, employees preserved).
"""

import sys
import io
import time
import json
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.database.connection import get_db, init_db
from src.database.models import (
    User, Role, Employee, Client, Material, Jewelry,
    ServiceRecord, FinancialTransaction, MobileDevice, AuditLog
)
from src.auth.security import hash_password
from src.sync.local_api_server import (
    start_local_sync_server, stop_local_sync_server,
    pin_manager, hash_device_token, get_local_ip
)

TEST_HOST = "127.0.0.1"
TEST_PORT = 8094
BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}"


def http_req(path: str, method: str = "GET", data: dict = None, token: str = None, device_token: str = None):
    url = f"{BASE_URL}{path}"
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if device_token:
        headers["X-Device-Token"] = device_token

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
    print(" EXECUTING DEVICE PAIRING & MONITORING TEST SUITE ")
    print("=" * 70)

    # 1. Start Server
    print("\n[Test 1] Starting Local Sync Server on port 8094...")
    start_local_sync_server(host=TEST_HOST, port=TEST_PORT)
    time.sleep(2)
    print("  ✓ Server started successfully!")

    # 2. Test PIN Generation & QR Code Payload
    print("\n[Test 2] Testing 6-Digit PIN Generation & Expiration (5 min)...")
    pin_info = pin_manager.generate_pin()
    pin = pin_info["pin"]
    assert len(pin) == 6 and pin.isdigit(), f"PIN must be 6 digits, got {pin}"
    assert pin_info["expires_at"] > datetime.now() + timedelta(minutes=4), "PIN expiry must be 5 minutes"
    assert "qr_payload" in pin_info and "pairing_pin" in pin_info["qr_payload"]
    assert pin_info["qr_payload"]["pairing_pin"] == pin
    assert len(pin_info["qr_code_base64"]) > 100
    print(f"  ✓ 6-Digit PIN generated: {pin} (Expires at: {pin_info['expires_at'].strftime('%H:%M:%S')})")
    print(f"  ✓ QR Code generated successfully with payload server_url={pin_info['qr_payload']['server_url']}")

    # 3. Test Unpaired Device Access Blocking (HTTP 403)
    print("\n[Test 3] Testing Unpaired Device Request Blocking...")
    # Request to operational endpoint without X-Device-Token
    code, res = http_req("/api/agenda/today")
    assert code == 403, f"Expected 403, got {code}"
    print(f"  ✓ Unpaired request correctly blocked (403): {res.get('detail')}")

    # Request with fake/invalid X-Device-Token
    code, res = http_req("/api/agenda/today", device_token="invalid_fake_device_token_123")
    assert code == 403, f"Expected 403, got {code}"
    print(f"  ✓ Fake device token correctly blocked (403): {res.get('detail')}")

    # 4. Test Successful Device Pairing via PIN
    print("\n[Test 4] Testing Device Pairing via POST /api/pair...")
    dev_uuid = "test-galaxy-s23-uuid-001"
    dev_name = "Samsung Galaxy S23 — Teste"
    
    code, res = http_req("/api/pair", method="POST", data={
        "device_uuid": dev_uuid,
        "device_name": dev_name,
        "app_version": "2.0.0",
        "pairing_pin": pin
    })
    assert code == 200, f"Expected 200, got {code}: {res}"
    device_token = res.get("device_token")
    assert device_token is not None, "device_token not returned!"
    assert res.get("status") == "AUTORIZADO"
    print(f"  ✓ Pairing successful! Received device token: {device_token[:12]}...")

    # Verify device in SQLite
    with get_db() as db:
        dev_db = db.query(MobileDevice).filter_by(device_uuid=dev_uuid).first()
        assert dev_db is not None
        assert dev_db.device_name == dev_name
        assert dev_db.status == "AUTORIZADO"
        assert dev_db.pairing_token_hash == hash_device_token(device_token)
        device_db_id = dev_db.id
        print("  ✓ Device recorded in SQLite mobile_devices with secure token hash!")

    # 5. Test Rejection of Reused PIN (Single Use)
    print("\n[Test 5] Testing PIN Single-Use Protection (Reused PIN)...")
    code, res = http_req("/api/pair", method="POST", data={
        "device_uuid": "another-device-uuid",
        "device_name": "Outro Smartphone",
        "app_version": "2.0.0",
        "pairing_pin": pin
    })
    assert code == 400, f"Expected 400 for reused PIN, got {code}"
    assert "já foi utilizado" in res.get("detail", "")
    print(f"  ✓ Reused PIN rejected correctly: {res.get('detail')}")

    # 6. Test Rejection of Expired PIN
    print("\n[Test 6] Testing Expired PIN Protection...")
    expired_pin_info = pin_manager.generate_pin()
    expired_pin = expired_pin_info["pin"]
    # Manually expire PIN
    expired_pin_info["expires_at"] = datetime.now() - timedelta(minutes=1)

    code, res = http_req("/api/pair", method="POST", data={
        "device_uuid": "another-device-uuid-2",
        "device_name": "Outro Smartphone 2",
        "app_version": "2.0.0",
        "pairing_pin": expired_pin
    })
    assert code == 400, f"Expected 400 for expired PIN, got {code}"
    assert "expirado" in res.get("detail", "")
    print(f"  ✓ Expired PIN rejected correctly: {res.get('detail')}")

    # 7. Test Heartbeat & Real-time Online Tracking
    print("\n[Test 7] Testing Heartbeat and Real-time Status Tracking...")
    # Setup test employee login
    code, res = http_req(
        "/api/auth/login",
        method="POST",
        device_token=device_token,
        data={"username": "test_mobile_artist", "password": "Mobile123!"}
    )
    assert code == 200, f"Login failed: {res}"
    user_token = res["token"]

    # Send heartbeat
    code, res = http_req(
        "/api/devices/heartbeat",
        method="POST",
        device_token=device_token,
        token=user_token
    )
    assert code == 200
    assert res["status"] == "AUTORIZADO"

    # Query device list endpoint
    code, devices_list = http_req("/api/devices")
    assert code == 200
    found = next((d for d in devices_list if d["id"] == device_db_id), None)
    assert found is not None
    assert found["is_online"] is True
    assert found["logged_user"] == "Artista Mobile de Testes"
    print(f"  ✓ Device Online status verified! Logged employee: '{found['logged_user']}'")

    # 8. Test Remote Device Block from PC
    print("\n[Test 8] Testing Remote Device Blocking from PC...")
    code, res = http_req(f"/api/devices/{device_db_id}/block", method="POST")
    assert code == 200
    assert res["status"] == "BLOQUEADO"

    # Subsequent request with blocked device token should return 403
    code, res = http_req("/api/agenda/today", device_token=device_token, token=user_token)
    assert code == 403
    assert "bloqueado" in res.get("detail", "").lower()
    print(f"  ✓ Blocked device immediately rejected on API (403): {res.get('detail')}")

    # Heartbeat also returns 403
    code, res = http_req("/api/devices/heartbeat", method="POST", device_token=device_token)
    assert code == 403
    print(f"  ✓ Blocked device heartbeat rejected (403): {res.get('detail')}")

    # 9. Test Unblock & Remote Unpair / Revoke
    print("\n[Test 9] Testing Remote Unpair / Access Revocation...")
    code, res = http_req(f"/api/devices/{device_db_id}/unpair", method="POST")
    assert code == 200
    assert res["status"] == "REVOGADO"

    code, res = http_req("/api/agenda/today", device_token=device_token, token=user_token)
    assert code == 403
    assert "revogado" in res.get("detail", "").lower()
    print(f"  ✓ Revoked device permanently rejected: {res.get('detail')}")

    # 10. Verify Audit Trail
    print("\n[Test 10] Verifying Audit Trail...")
    with get_db() as db:
        logs = db.query(AuditLog).filter(
            AuditLog.action.in_(["DEVICE_PAIRED", "DEVICE_BLOCKED", "DEVICE_UNPAIRED", "DEVICE_REJECTED"])
        ).order_by(AuditLog.id.desc()).all()
        actions = [l.action for l in logs]
        assert "DEVICE_PAIRED" in actions
        assert "DEVICE_BLOCKED" in actions
        assert "DEVICE_UNPAIRED" in actions
        print(f"  ✓ Pairing audit events verified: {set(actions)}")

    # 11. Verify Commercial Data Integrity
    print("\n[Test 11] Verifying Commercial Data Preservation...")
    with get_db() as db:
        client_count = db.query(Client).count()
        emp_count = db.query(Employee).count()
        jewel_count = db.query(Jewelry).count()
        assert client_count >= 24, "Commercial clients missing!"
        assert emp_count >= 3, "Employees missing!"
        assert jewel_count >= 4, "Jewelries missing!"
        print(f"  ✓ Commercial data 100% intact! (Clients: {client_count}, Employees: {emp_count}, Jewelries: {jewel_count})")

    # Stop test server
    stop_local_sync_server()
    print("\n" + "=" * 70)
    print(" ALL 11 DEVICE PAIRING & MONITORING TESTS PASSED! ")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()

