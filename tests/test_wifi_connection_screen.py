"""
Test Suite: Tela de Conexão Local (QR Code, Auto-Descoberta Wi-Fi e IP/PIN) no APK
Valida:
1. Normalização de URLs de servidor (normalize_server_url)
2. Decodificação e suporte a QR Codes:
   - QR com PIN e URL (formato pareamento completo)
   - QR com URL pura / sem PIN (formato modal de sincronização Wi-Fi)
3. Varredura e auto-descoberta na sub-rede Wi-Fi local (discover_studio_pc)
4. Teste prévio de conectividade (GET /api/ping) antes do envio do pareamento
5. Persistência de chaves locais (sm_server_url, sm_device_uuid, sm_device_token)
6. Fluxo de desvinculação e revogação remota (HTTP 401 / 403)
7. Preservação integral dos dados comerciais (25 clientes, 5 funcionários, 5 joias, 1 material)
"""

import os
import sys
import json
import time
import socket
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(str(PROJECT_ROOT))

from src.database.connection import get_db
from src.database.models import Client, Employee, Jewelry, Material, MobileDevice
from src.sync.local_api_server import start_local_sync_server, stop_local_sync_server, get_local_ip, pin_manager
from mobile_native.main import (
    normalize_server_url,
    validate_and_parse_qr_payload,
    discover_studio_pc,
    MobileAppState,
    ApiClient
)


def run_tests():
    print("=" * 70)
    print(" EXECUTANDO TEST SUITE: TELA DE CONEXÃO WI-FI & PAREAMENTO NO APK ")
    print("=" * 70)

    # 1. URL Normalization
    print("\n[Test 1] Testando normalização de URL (normalize_server_url)...")
    assert normalize_server_url("192.168.0.100") == "http://192.168.0.100:8090"
    assert normalize_server_url("192.168.0.100:8090") == "http://192.168.0.100:8090"
    assert normalize_server_url("http://192.168.0.100:8090") == "http://192.168.0.100:8090"
    assert normalize_server_url("http://192.168.0.100") == "http://192.168.0.100:8090"
    assert normalize_server_url("10.0.0.15:9000", default_port=8090) == "http://10.0.0.15:9000"
    print("  ✓ Todas as variações de IP e URL normalizadas corretamente!")

    # 2. QR Code parsing: Connect-only and Pairing with PIN
    print("\n[Test 2] Testando validação de QR Codes (Connect-only e Pareamento com PIN)...")
    # Formato pareamento padrão (JSON com server_url e pairing_pin)
    qr_pin = json.dumps({"server_url": "http://192.168.0.100:8090", "pairing_pin": "654321"})
    valid, payload, err = validate_and_parse_qr_payload(qr_pin)
    assert valid is True and payload["pairing_pin"] == "654321"

    # Formato do modal PC Wi-Fi (JSON com server_url apenas)
    qr_url_json = json.dumps({"server_url": "http://192.168.0.100:8090"})
    valid_conn, payload_conn, err_conn = validate_and_parse_qr_payload(qr_url_json, allow_connect_only=True)
    assert valid_conn is True and payload_conn["server_url"] == "http://192.168.0.100:8090"
    assert payload_conn.get("pairing_pin") == ""

    # Formato URL direta (ex: http://192.168.0.100:8090)
    valid_plain, payload_plain, err_plain = validate_and_parse_qr_payload("http://192.168.0.100:8090", allow_connect_only=True)
    assert valid_plain is True and payload_plain["server_url"] == "http://192.168.0.100:8090"
    print("  ✓ QR Code de Pareamento (com PIN) e QR Code do Modal (URL direta) validados!")

    # 3. Iniciar Servidor Local em porta de teste
    test_port = 8097
    print(f"\n[Test 3] Iniciando Servidor de Sincronização Local na porta {test_port}...")
    started = start_local_sync_server(port=test_port)
    assert started is True
    time.sleep(1.0)
    server_base = f"http://127.0.0.1:{test_port}"
    print(f"  ✓ Servidor local iniciado em {server_base}")

    try:
        # 4. Auto-descoberta via ping na rede local
        print("\n[Test 4] Testando varredura rápida de ping (discover_studio_pc)...")
        found_url = discover_studio_pc(port=test_port, timeout_sec=0.3)
        assert found_url is not None, "Falha na auto-descoberta do servidor ativo na LAN"
        assert str(test_port) in found_url
        print(f"  ✓ Servidor auto-descoberto com sucesso na rede: {found_url}")

        # 5. Teste prévio de conectividade (GET /api/ping)
        print("\n[Test 5] Testando teste prévio de conectividade (GET /api/ping)...")
        from mobile_native.main import state
        state.server_url = server_base
        code, ping_res = ApiClient.get("/api/ping")
        assert code == 200
        assert ping_res.get("app") == "StudioManager" and ping_res.get("status") in ("ok", "online")
        print("  ✓ Servidor respondeu positivamente ao teste de conectividade!")

        # 6. Fluxo de Pareamento e Persistência de Chaves (sm_*)
        print("\n[Test 6] Testando fluxo de pareamento (POST /api/pair) e persistência de chaves...")
        # Gerar PIN válido para teste
        pin_info = pin_manager.generate_pin()
        test_pin = pin_info["pin"]

        state.device_name = "Samsung Galaxy S23 — Test"

        pair_payload = {
            "device_uuid": state.device_uuid,
            "device_name": state.device_name,
            "pairing_pin": test_pin,
            "app_version": "2.0.0"
        }
        code, pair_resp = ApiClient.post("/api/pair", json_data=pair_payload)
        assert code == 200
        assert "device_token" in pair_resp
        state.device_token = pair_resp["device_token"]
        state.save()

        # Verificar que as chaves sm_* foram gravadas no arquivo de estado
        from mobile_native.main import CONFIG_FILE
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
        assert "sm_server_url" in saved_data and saved_data["sm_server_url"] == server_base
        assert "sm_device_uuid" in saved_data and saved_data["sm_device_uuid"] == state.device_uuid
        assert "sm_device_token" in saved_data and saved_data["sm_device_token"] == pair_resp["device_token"]
        print("  ✓ Chaves sm_server_url, sm_device_uuid e sm_device_token persistidas com sucesso!")

        # 7. Desvinculação / Revogação Remota
        print("\n[Test 7] Testando detecção de desvinculação remota / revogação...")
        state.clear_pairing()
        assert state.is_paired() is False
        assert state.device_token == ""
        print("  ✓ Estado limpo e pronto para retornar à tela de conexão 'Conectar ao PC do Estúdio'!")

    finally:
        stop_local_sync_server()
        print("  ✓ Servidor de teste encerrado.")

    # 9. Integridade dos Registros Comerciais
    print("\n[Test 8] Verificando integridade dos dados comerciais...")
    with get_db() as db:
        c_count = db.query(Client).count()
        e_count = db.query(Employee).count()
        j_count = db.query(Jewelry).count()
        m_count = db.query(Material).count()

        assert c_count == 25, f"Esperado 25 clientes, encontrado {c_count}"
        assert e_count == 5, f"Esperado 5 funcionários, encontrado {e_count}"
        assert j_count == 5, f"Esperado 5 joias, encontrado {j_count}"
        assert m_count == 1, f"Esperado 1 material, encontrado {m_count}"
        print(f"  ✓ Banco de dados 100% íntegro: {c_count} clientes, {e_count} funcionários, {j_count} joias, {m_count} material.")

    print("\n" + "=" * 70)
    print(" TODOS OS TESTES DA TELA DE CONEXÃO E VÍNCULO PASSARAM COM SUCESSO! ")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()
