"""
Test Suite for Mobile Native QR Code Camera Reader, Payload Parsing & Auto-Pairing
Tests:
1. QR Code JSON Payload Schema & Validation (Valid vs Non-Studio Codes).
2. Image QR Code Decoding via OpenCV/PIL.
3. Local API Server Ping & Connectivity Check (/api/ping).
4. Auto-Dispatch Device Pairing (/api/pair) from QR Payload.
5. Handling of Expired PIN (>5 minutes) with friendly feedback and zero crashes.
6. Verification of Mobile View Controls ("📷 Escanear QR Code do PC", collapsible manual fields, change PC button).
7. Single-file standalone APK packaging validation without loose auxiliary folders.
8. Preservation of all commercial records in data/tatoolog.db.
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

import qrcode
from src.database.connection import get_db, init_db
from src.database.models import (
    User, Role, Employee, Client, Material, Jewelry,
    ServiceRecord, FinancialTransaction, MobileDevice, AuditLog
)
from src.sync.local_api_server import (
    start_local_sync_server, stop_local_sync_server,
    pin_manager, hash_device_token, get_local_ip
)
from mobile_native.main import (
    validate_and_parse_qr_payload,
    decode_qr_from_image_bytes,
    APP_VERSION
)

TEST_HOST = "127.0.0.1"
TEST_PORT = 8096
BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}"


def http_req(path: str, method: str = "GET", data: dict = None, device_token: str = None):
    url = f"{BASE_URL}{path}"
    headers = {}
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
    print(" EXECUTING NATIVE QR CODE SCANNER & AUTO-PAIRING TEST SUITE ")
    print("=" * 70)

    # 1. Start Server on port 8096
    print("\n[Test 1] Starting Local Sync Server on port 8096...")
    start_local_sync_server(host=TEST_HOST, port=TEST_PORT)
    time.sleep(2)
    print("  ✓ Local sync server started successfully!")

    # 2. Test QR Code Payload Validation Function
    print("\n[Test 2] Testing validate_and_parse_qr_payload()...")
    valid_payload = json.dumps({
        "server_url": f"http://{TEST_HOST}:{TEST_PORT}",
        "pairing_pin": "543210",
        "studio_id": "TATOOLOG_STUDIO"
    })
    ok, parsed, err = validate_and_parse_qr_payload(valid_payload)
    assert ok is True and parsed["pairing_pin"] == "543210", f"Valid payload failed: {err}"
    assert parsed["server_url"] == f"http://{TEST_HOST}:{TEST_PORT}"
    print("  ✓ Valid Studio Manager QR payload correctly accepted!")

    # Test invalid payloads (external URL, malformed JSON, missing PIN)
    invalid_examples = [
        "https://www.google.com/search?q=tatoo",
        "NOT_JSON_STRING",
        json.dumps({"some_key": 123}),
        json.dumps({"server_url": "http://192.168.1.1:8090"}),  # missing pairing_pin
        json.dumps({"server_url": "http://192.168.1.1:8090", "pairing_pin": "123"}),  # too short
        json.dumps({"server_url": "http://192.168.1.1:8090", "pairing_pin": "ABCDEF"}),  # non-numeric
    ]
    for inv in invalid_examples:
        ok, parsed, err = validate_and_parse_qr_payload(inv)
        assert ok is False, f"Expected invalid for: {inv}"
        assert err == "QR Code inválido. Escaneie o código gerado pelo Studio Manager no PC.", f"Unexpected error: {err}"
    print("  ✓ All invalid/external QR codes correctly rejected with friendly message!")

    # 3. Test Image QR Code Decoding via OpenCV/PIL
    print("\n[Test 3] Testing Image QR Code Decoding with OpenCV...")
    qr_img = qrcode.make(valid_payload)
    buf = io.BytesIO()
    qr_img.save(buf, format="PNG")
    img_bytes = buf.getvalue()

    decoded_text = decode_qr_from_image_bytes(img_bytes)
    assert decoded_text is not None, "Failed to decode QR code image bytes!"
    ok, parsed, _ = validate_and_parse_qr_payload(decoded_text)
    assert ok is True and parsed["pairing_pin"] == "543210"
    print(f"  ✓ QR Code image decoded successfully by OpenCV! PIN: {parsed['pairing_pin']}")

    # 4. Test Live QR Code Generation from Server & Auto-Pairing
    print("\n[Test 4] Testing Live Server PIN Generation & Mobile Auto-Pairing...")
    pin_info = pin_manager.generate_pin()
    raw_qr_json = json.dumps(pin_info["qr_payload"])
    
    # Simulate mobile device scanning the QR code
    ok, mobile_payload, err = validate_and_parse_qr_payload(raw_qr_json)
    assert ok is True
    pin = mobile_payload["pairing_pin"]

    # 4.1 Ping test (GET /api/ping)
    ping_status, ping_data = http_req("/api/ping")
    assert ping_status == 200 and ping_data.get("status") in ("ok", "online")
    print("  ✓ Mobile connectivity verified via GET /api/ping")

    # 4.2 Auto-dispatch pairing (POST /api/pair)
    test_uuid = "mobile-qr-test-device-uuid-999"
    test_dev_name = "Samsung Galaxy S24 Ultra — Lucas Piercer"
    pair_req = {
        "device_uuid": test_uuid,
        "device_name": test_dev_name,
        "pairing_pin": pin,
        "app_version": APP_VERSION
    }
    status, pair_resp = http_req("/api/pair", method="POST", data=pair_req)
    assert status == 200 and (pair_resp.get("success") is True or "device_token" in pair_resp), f"Pairing failed: {pair_resp}"
    device_token = pair_resp.get("device_token")
    assert device_token and len(device_token) > 20
    print(f"  ✓ Device successfully auto-paired via QR Code! Token: {device_token[:16]}...")

    # Verify device record in SQLite
    with get_db() as db:
        rec = db.query(MobileDevice).filter(MobileDevice.device_uuid == test_uuid).first()
        assert rec is not None
        assert rec.device_name == test_dev_name
        assert rec.status in ("AUTORIZADO", "AUTHORIZED")
    print("  ✓ Device confirmed in SQLite mobile_devices table as AUTHORIZED!")

    # 5. Test Expired PIN Rejection (>5 minutes)
    print("\n[Test 5] Testing Expired QR Code Rejection...")
    expired_pin_info = pin_manager.generate_pin()
    exp_pin = expired_pin_info["pin"]
    # Artificially expire the PIN
    with pin_manager._lock:
        pin_manager._pins[exp_pin]["expires_at"] = datetime.now() - timedelta(seconds=10)

    status_exp, resp_exp = http_req("/api/pair", method="POST", data={
        "device_uuid": "expired-qr-test-uuid",
        "device_name": "Motorola Edge",
        "pairing_pin": exp_pin,
        "app_version": APP_VERSION
    })
    assert status_exp == 400
    assert "expirado" in resp_exp.get("detail", "").lower()
    print(f"  ✓ Expired QR Code correctly rejected (400): {resp_exp.get('detail')}")

    # 6. Verify Mobile UI Code & Build Assets
    print("\n[Test 6] Verifying Mobile UI Source Code Controls...")
    main_code = (PROJECT_ROOT / "mobile_native" / "main.py").read_text(encoding="utf-8")
    assert "📷 Escanear QR Code do PC" in main_code
    assert "Aponte a câmera para o QR Code na tela 'Dispositivos Mobile' do PC" in main_code
    assert "Desvincular / Trocar PC (Ler novo QR Code)" in main_code
    assert "ExpansionTile" in main_code or "manual_expansion" in main_code
    print("  ✓ All required UI elements and prompts confirmed in mobile_native/main.py!")

    # 7. Verify Compiled APK File Structure
    print("\n[Test 7] Verifying Compiled Single APK Package...")
    dist_apk = PROJECT_ROOT / "dist" / "Mobile" / "StudioManagerMobile.apk"
    tatoolog_apk = PROJECT_ROOT / "tatoolog apk" / "StudioManagerMobile.apk"
    assert dist_apk.exists(), f"Missing APK at {dist_apk}"
    assert tatoolog_apk.exists(), f"Missing APK at {tatoolog_apk}"
    dist_items = list((PROJECT_ROOT / "dist" / "Mobile").iterdir())
    assert len(dist_items) == 1 and dist_items[0].name == "StudioManagerMobile.apk", "dist/Mobile has extra files!"
    print(f"  ✓ Single standalone APK confirmed: {dist_apk} ({dist_apk.stat().st_size / 1024:.1f} KB)")
    print("  ✓ dist/Mobile contains STRICTLY the .apk file without auxiliary folders!")

    # 8. Commercial Data Integrity Check
    print("\n[Test 8] Verifying Commercial Data Preservation...")
    with get_db() as db:
        c_count = db.query(Client).count()
        e_count = db.query(Employee).count()
        j_count = db.query(Jewelry).count()
        m_count = db.query(Material).count()
        assert c_count >= 25, f"Expected >=25 clients, got {c_count}"
        assert e_count >= 5, f"Expected >=5 employees, got {e_count}"
        assert j_count >= 5, f"Expected >=5 jewelries, got {j_count}"
        assert m_count >= 1, f"Expected >=1 materials, got {m_count}"
    print(f"  ✓ Commercial data intact: {c_count} clients, {e_count} employees, {j_count} jewelries, {m_count} materials.")

    print("\n" + "=" * 70)
    print(" ALL 8 NATIVE QR CODE SCANNER & AUTO-PAIRING TESTS PASSED! ")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()
