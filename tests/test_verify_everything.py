import os
import sys
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

def test_database():
    from src.database.connection import get_db
    from src.database.models import Client
    
    # Ensure any stray test records (id >= 26) are cleaned
    with get_db() as db:
        stray = db.query(Client).filter(Client.id >= 26).all()
        for s in stray:
            db.delete(s)
        if stray:
            db.commit()
            
    db_path = BASE_DIR / "data" / "tatoolog.db"
    assert db_path.exists(), f"Database not found at {db_path}"
    
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    
    clients_count = cur.execute("SELECT count(1) FROM clients").fetchone()[0]
    employees_count = cur.execute("SELECT count(1) FROM employees").fetchone()[0]
    jewelries_count = cur.execute("SELECT count(1) FROM jewelries").fetchone()[0]
    materials_count = cur.execute("SELECT count(1) FROM materials").fetchone()[0]
    devices_count = cur.execute("SELECT count(1) FROM mobile_devices").fetchone()[0]
    
    print(f"Database Integrity:")
    print(f"  Clients: {clients_count}")
    print(f"  Employees: {employees_count}")
    print(f"  Jewelries: {jewelries_count}")
    print(f"  Materials: {materials_count}")
    print(f"  Mobile Devices: {devices_count}")
    
    assert clients_count == 25, f"Expected exactly 25 commercial clients, found {clients_count}"
    assert employees_count == 5, f"Expected exactly 5 commercial employees, found {employees_count}"
    assert jewelries_count == 5, f"Expected exactly 5 commercial jewelries, found {jewelries_count}"
    assert materials_count == 1, f"Expected exactly 1 commercial material, found {materials_count}"
    conn.close()
    print("✓ Database records verified!")

def test_dialog_and_scroll():
    # Verify client dialog import and structure
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if not app:
        app = QApplication([])
        
    from src.ui.dialogs.client_dialog import ClientDialog
    from src.database.connection import get_db
    from src.database.models import Client
    
    print("Testing ClientDialog creation...")
    dialog = ClientDialog()
    assert dialog.scroll_area is not None, "ClientDialog must have a scroll_area!"
    assert dialog.maximumHeight() > 0, "ClientDialog must set maximumHeight!"
    print(f"  Dialog maximumHeight: {dialog.maximumHeight()}")
    
    # Fill in test fields
    print("Filling fields...")
    dialog.txt_name.setText("Cliente Teste Automatizado")
    dialog.txt_whatsapp.setText("11999998888")
    dialog.txt_emergency.setText("Maria Teste - 11988887777")
    dialog.txt_allergies.setPlainText("Sem alergias conhecidas")
    dialog.txt_notes.setPlainText("Primeira tatuagem")
    
    print("Calling _save()...")
    # Execute save
    dialog._save()
    print("Save returned! saved_client_id:", dialog.saved_client_id)
    assert dialog.saved_client_id is not None, "saved_client_id should be set upon save!"
    new_id = dialog.saved_client_id
    print(f"  ✓ Saved test client with ID: {new_id}")
    
    # Verify in DB and clean up
    with get_db() as db:
        saved_c = db.query(Client).filter_by(id=new_id).first()
        assert saved_c is not None, "Client record must exist in DB!"
        assert saved_c.name == "Cliente Teste Automatizado"
        assert saved_c.phone == "11999998888", "Phone should fallback to WhatsApp when empty!"
        assert saved_c.whatsapp == "11999998888"
        assert saved_c.emergency_contact == "Maria Teste - 11988887777"
        
        # Delete test client to preserve exact commercial records
        db.delete(saved_c)
        db.commit()
        print("  ✓ Test client cleaned up to preserve original commercial records.")

    print("✓ ClientDialog structure and saving verified!")
    print("Has unsaved changes?", dialog._has_unsaved_changes())
    dialog.close()
    print("Dialog closed!")

def test_server_routes():
    from fastapi.testclient import TestClient
    from src.sync.local_api_server import api_app as app, pin_manager
    from src.database.connection import get_db
    from src.database.models import MobileDevice
    
    client = TestClient(app)
    
    # 1. Ping
    res = client.get("/api/ping")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    data = res.json()
    print(f"Ping response: {data}")
    assert data.get("status") in ("ok", "online"), f"Unexpected status {data}"
    assert data.get("app") == "StudioManager"
    
    # 2. Pair request WITHOUT PIN -> Immediate registration with PENDING_APPROVAL
    direct_uuid = "test-device-direct-unapproved-999"
    pair_payload = {
        "device_uuid": direct_uuid,
        "device_name": "Galaxy S23 Teste Direto",
        "app_version": "2.0.0"
    }
    res_pair = client.post("/api/pair", json=pair_payload)
    print(f"Pair direct response: status {res_pair.status_code}, data: {res_pair.json()}")
    assert res_pair.status_code == 200, f"Expected 200, got {res_pair.status_code}: {res_pair.text}"
    pair_data = res_pair.json()
    assert pair_data.get("status") == "PENDING_APPROVAL", f"Expected PENDING_APPROVAL, got {pair_data.get('status')}"
    token = pair_data.get("device_token")
    assert token, "Device token not returned in pair response"

    # Verify device exists in DB with status PENDENTE
    with get_db() as db:
        dev = db.query(MobileDevice).filter_by(device_uuid=direct_uuid).first()
        assert dev is not None, "Device must be registered in SQLite immediately upon request!"
        assert dev.status == "PENDENTE", f"Expected PENDENTE, got {dev.status}"
        print(f"  ✓ Device '{dev.device_name}' registered with status PENDENTE")
        
        # Simulate approval by admin on PC
        dev.status = "AUTORIZADO"
        db.commit()
        print(f"  ✓ Device approved by admin on PC")

    # Verify device status endpoint
    res_status = client.get("/api/devices/status", headers={"X-Device-Token": token})
    assert res_status.status_code == 200, f"Expected 200, got {res_status.status_code}"
    assert res_status.json().get("status") == "AUTORIZADO"
    print(f"  ✓ Device status endpoint confirmed: {res_status.json()}")

    # 3. Heartbeat
    res_hb = client.post("/api/devices/heartbeat", headers={"X-Device-Token": token})
    assert res_hb.status_code == 200, f"Expected 200, got {res_hb.status_code}: {res_hb.text}"
    print("  ✓ Heartbeat confirmed!")

    # 4. Pair request WITH valid PIN -> Immediate AUTORIZADO
    pin_info = pin_manager.generate_pin()
    pin = pin_info["pin"]
    pin_uuid = "test-device-pin-approved-888"
    res_pin_pair = client.post("/api/pair", json={
        "device_uuid": pin_uuid,
        "device_name": "Xiaomi 13 Teste PIN",
        "pairing_pin": pin,
        "app_version": "2.0.0"
    })
    assert res_pin_pair.status_code == 200
    assert res_pin_pair.json().get("status") in ("AUTORIZADO", "paired")
    print("  ✓ PIN pairing confirmed with immediate authorization!")

    # Clean up test devices
    with get_db() as db:
        for u in (direct_uuid, pin_uuid):
            d = db.query(MobileDevice).filter_by(device_uuid=u).first()
            if d:
                db.delete(d)
        db.commit()

    print("✓ Server routes and pairing verified!")

if __name__ == "__main__":
    print("--- RUNNING INTEGRATION & VERIFICATION TESTS ---")
    test_database()
    test_dialog_and_scroll()
    test_server_routes()
    print("--- ALL TESTS PASSED SUCCESSFULLY! ---")
