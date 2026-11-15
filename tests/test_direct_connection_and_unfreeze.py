import sys
import json
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from src.sync.local_api_server import api_app, start_local_sync_server, stop_local_sync_server
from src.database.connection import get_db
from src.database.models import MobileDevice, Client, Employee, Jewelry, Material

def test_unfreeze_and_direct_connection():
    print("=" * 70)
    print(" TEST SUITE: DESTRAVAMENTO DO APK E REGISTRO DIRETO NO PC ")
    print("=" * 70)

    client = TestClient(api_app)

    # 1. Non-blocking ping test
    print("\n[Test 1] Testando /api/ping com resposta imediata...")
    res = client.get("/api/ping")
    assert res.status_code == 200
    ping_data = res.json()
    assert ping_data["status"] == "online"
    assert ping_data["app"] == "StudioManager"
    print(f"  ✓ Ping imediato respondeu: {ping_data['url']}")

    # 2. Direct pairing request without PIN (Celular conecta pelo IP e solicita autorização)
    print("\n[Test 2] Testando solicitação direta de conexão sem PIN (POST /api/pair)...")
    dev_uuid = "test-device-uuid-direct-unfreeze-101"
    dev_name = "Xiaomi Poco X5 — Artista Convidado"
    res_pair = client.post("/api/pair", json={
        "device_uuid": dev_uuid,
        "device_name": dev_name,
        "app_version": "2.0.0"
    })
    assert res_pair.status_code == 200, f"Expected 200, got {res_pair.status_code}: {res_pair.text}"
    pair_data = res_pair.json()
    assert pair_data["status"] == "PENDING_APPROVAL"
    assert pair_data["message"] == "Aguardando liberação no PC"
    dev_token = pair_data.get("device_token")
    assert dev_token is not None, "device_token deve ser retornado!"
    print(f"  ✓ Retorno recebido: status={pair_data['status']}, msg='{pair_data['message']}'")

    # 3. Aparição imediata no PC
    print("\n[Test 3] Verificando se o aparelho apareceu no PC com status PENDENTE...")
    with get_db() as db:
        dev_db = db.query(MobileDevice).filter_by(device_uuid=dev_uuid).first()
        assert dev_db is not None, "Dispositivo não encontrado no banco SQLite!"
        assert dev_db.device_name == dev_name
        assert dev_db.status == "PENDENTE", f"Esperado PENDENTE, obtido {dev_db.status}"
        print(f"  ✓ Dispositivo '{dev_db.device_name}' registrado imediatamente no banco com status PENDENTE!")

    # 4. Status endpoint check while pending
    print("\n[Test 4] Verificando endpoint /api/devices/status enquanto pendente...")
    res_status = client.get("/api/devices/status", headers={"X-Device-Token": dev_token})
    assert res_status.status_code == 200
    status_data = res_status.json()
    assert status_data["status"] == "PENDENTE"
    assert status_data["is_authorized"] is False
    print("  ✓ Aparelho detecta status PENDENTE e continua aguardando.")

    # 5. Aprovação pelo Administrador no PC
    print("\n[Test 5] Simulando clique em '✅ Autorizar Dispositivo' no PC...")
    with get_db() as db:
        dev_db = db.query(MobileDevice).filter_by(device_uuid=dev_uuid).first()
        dev_db.status = "AUTORIZADO"
        db.commit()

    # 6. Status endpoint check after approval
    print("\n[Test 6] Verificando se o APK detecta a autorização imediatamente...")
    res_status_after = client.get("/api/devices/status", headers={"X-Device-Token": dev_token})
    assert res_status_after.status_code == 200
    status_data_after = res_status_after.json()
    assert status_data_after["status"] == "AUTORIZADO"
    assert status_data_after["is_authorized"] is True
    print("  ✓ APK detectou autorização imediata (status: AUTORIZADO)!")

    # 7. Heartbeat after authorization
    print("\n[Test 7] Testando envio de Heartbeat após autorização...")
    res_hb = client.post("/api/devices/heartbeat", headers={"X-Device-Token": dev_token})
    assert res_hb.status_code == 200
    print("  ✓ Heartbeat autorizado com sucesso (HTTP 200)!")

    # 8. Clean up test device
    with get_db() as db:
        dev_to_del = db.query(MobileDevice).filter_by(device_uuid=dev_uuid).first()
        if dev_to_del:
            db.delete(dev_to_del)
            db.commit()
    print("  ✓ Registro de teste removido com segurança.")

    # 9. Verify commercial data integrity
    print("\n[Test 8] Verificando integridade dos dados comerciais...")
    with get_db() as db:
        c = db.query(Client).count()
        e = db.query(Employee).count()
        j = db.query(Jewelry).count()
        m = db.query(Material).count()
        assert c == 25, f"Esperado 25 clientes, encontrado {c}"
        assert e == 5, f"Esperado 5 funcionários, encontrado {e}"
        assert j == 5, f"Esperado 5 joias, encontrado {j}"
        assert m == 1, f"Esperado 1 material, encontrado {m}"
        print(f"  ✓ Dados comerciais 100% íntegros ({c} clientes, {e} funcionários, {j} joias, {m} material).")

    print("\n" + "=" * 70)
    print(" TODOS OS TESTES PASSARAM COM SUCESSO! ")
    print("=" * 70)

if __name__ == "__main__":
    test_unfreeze_and_direct_connection()

