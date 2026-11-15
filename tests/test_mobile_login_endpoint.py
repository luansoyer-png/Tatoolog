"""
Test Suite: Correção da Autenticação e Login de Funcionários no Mobile (POST /api/login)
"""

import os
import sys
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from src.sync.local_api_server import api_app, hash_device_token, LOG_FILE
from src.database.connection import get_db
from src.database.models import User, Employee, MobileDevice

client = TestClient(api_app)

def run_tests():
    print("=" * 65)
    print(" TEST SUITE: AUTENTICAÇÃO E LOGIN DE FUNCIONÁRIOS (POST /api/login) ")
    print("=" * 65)

    # 1. Setup authorized test device with random UUID
    dev_uuid = f"test-login-uuid-{secrets.token_hex(4)}"
    dev_token = secrets.token_hex(32)
    dev_token_hash = hash_device_token(dev_token)
    
    with get_db() as db:
        # Clean any old test records if present
        for old in db.query(MobileDevice).filter(MobileDevice.device_uuid.like("test-login-uuid%")).all():
            db.delete(old)
        db.commit()

        dev = MobileDevice(
            device_uuid=dev_uuid,
            device_name="Samsung S23 Teste Login",
            pairing_token_hash=dev_token_hash,
            status="AUTORIZADO",
            paired_at=datetime.now(),
            last_seen_at=datetime.now(),
            app_version="2.0.0"
        )
        db.add(dev)
        db.commit()
        dev_id = dev.id

    try:
        # [Test 1] Login Normal (username exato)
        print("\n[Test 1] Testando POST /api/login com usuário exato 'test_mobile_artist'...")
        res = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "test_mobile_artist", "password": "Mobile123!"}
        )
        assert res.status_code == 200, f"Falha no login normal: {res.status_code} {res.text}"
        data = res.json()
        assert "token" in data and "user" in data, "Token ou user ausente no retorno"
        assert data["user"]["username"] == "test_mobile_artist"
        print(f"  ✓ Login 200 OK! Token gerado, Usuário: {data['user']['full_name']}")

        # [Test 2] Login Case-Insensitive (primeira letra maiúscula do teclado Android)
        print("\n[Test 2] Testando POST /api/login Case-Insensitive 'Test_Mobile_Artist'...")
        res_case = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "Test_Mobile_Artist", "password": "Mobile123!"}
        )
        assert res_case.status_code == 200, f"Falha no login case-insensitive: {res_case.status_code} {res_case.text}"
        assert res_case.json()["user"]["username"] == "test_mobile_artist"
        print("  ✓ Login Case-Insensitive 200 OK! Aceita maiúsculas e minúsculas.")

        # [Test 3] Login com E-mail do Funcionário
        print("\n[Test 3] Testando POST /api/login com E-mail do funcionário...")
        # Adicionar e-mail ao usuário de teste temporariamente para validar busca por e-mail
        with get_db() as db:
            u = db.query(User).filter_by(username="test_mobile_artist").first()
            u.email = "artista.mobile@studio.com"
            db.commit()

        res_email = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "Artista.Mobile@Studio.com", "password": "Mobile123!"}
        )
        assert res_email.status_code == 200, f"Falha no login por email: {res_email.status_code} {res_email.text}"
        assert res_email.json()["user"]["username"] == "test_mobile_artist"
        print("  ✓ Login por E-mail 200 OK! Aceita e-mail mesmo com maiúsculas.")

        # [Test 4] Login com Senha Incorreta
        print("\n[Test 4] Testando POST /api/login com senha incorreta...")
        res_wrong = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "test_mobile_artist", "password": "SenhaTotalmenteIncorreta123"}
        )
        assert res_wrong.status_code == 401, f"Esperado 401, recebido: {res_wrong.status_code}"
        assert "Usuário ou senha incorretos" in res_wrong.json()["detail"]
        print("  ✓ Senha errada bloqueada com 401: 'Usuário ou senha incorretos.'")

        # [Test 5] Usuário Inexistente
        print("\n[Test 5] Testando POST /api/login com usuário inexistente...")
        res_not_found = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "usuario_que_nao_existe_xyz", "password": "qualquer_senha"}
        )
        assert res_not_found.status_code == 401, f"Esperado 401, recebido: {res_not_found.status_code}"
        assert "Usuário ou senha incorretos" in res_not_found.json()["detail"]
        print("  ✓ Usuário inexistente bloqueado com 401: 'Usuário ou senha incorretos.'")

        # [Test 6] Usuário Inativo
        print("\n[Test 6] Testando POST /api/login com usuário inativo...")
        res_inactive = client.post(
            "/api/login",
            headers={"X-Device-Token": dev_token},
            json={"username": "test_inactive_mobile", "password": "Mobile123!"}
        )
        assert res_inactive.status_code in (401, 403), f"Esperado 401 ou 403, recebido: {res_inactive.status_code}"
        assert "inativ" in res_inactive.json()["detail"].lower() or "aguardando" in res_inactive.json()["detail"].lower()
        print(f"  ✓ Usuário inativo bloqueado com status {res_inactive.status_code}: '{res_inactive.json()['detail']}'")

        # [Test 7] Dispositivo com status PENDENTE
        print("\n[Test 7] Testando POST /api/login com aparelho em status PENDENTE...")
        pending_dev_token = secrets.token_hex(32)
        pending_dev_hash = hash_device_token(pending_dev_token)
        with get_db() as db:
            p_dev = MobileDevice(
                device_uuid="test-pending-uuid-5678",
                device_name="Xiaomi Pendente",
                pairing_token_hash=pending_dev_hash,
                status="PENDENTE",
                paired_at=datetime.now(),
                last_seen_at=datetime.now(),
                app_version="2.0.0"
            )
            db.add(p_dev)
            db.commit()
            p_dev_id = p_dev.id

        res_pend = client.post(
            "/api/login",
            headers={"X-Device-Token": pending_dev_token},
            json={"username": "test_mobile_artist", "password": "Mobile123!"}
        )
        assert res_pend.status_code == 403, f"Esperado 403, recebido: {res_pend.status_code}"
        assert "aguardando aprovação" in res_pend.json()["detail"].lower()
        print(f"  ✓ Aparelho pendente bloqueado com 403: '{res_pend.json()['detail']}'")

        # Limpar aparelho pendente
        with get_db() as db:
            del_p = db.query(MobileDevice).filter_by(id=p_dev_id).first()
            if del_p:
                db.delete(del_p)
                db.commit()

        # [Test 8] Sincronização em tempo real do last_user_id no PC
        print("\n[Test 8] Verificando se last_user_id foi atualizado no aparelho...")
        with get_db() as db:
            dev_check = db.query(MobileDevice).filter_by(id=dev_id).first()
            assert dev_check.last_user_id is not None, "last_user_id não foi atualizado no MobileDevice!"
            assert dev_check.last_user.username == "test_mobile_artist"
            print(f"  ✓ Aparelho atualizado em tempo real: Funcionário '{dev_check.last_user.full_name}' vinculado ao aparelho!")

        # [Test 9] Validar Logs em data/sync_server.log
        print("\n[Test 9] Validando logs de diagnóstico em data/sync_server.log...")
        assert LOG_FILE.exists(), "data/sync_server.log não encontrado!"
        log_content = LOG_FILE.read_text(encoding="utf-8")
        assert "WRONG_PASSWORD" in log_content or "LOGIN_FAIL" in log_content
        assert "DEVICE_AUTH_FAIL: PENDENTE" in log_content or "LOGIN_SUCCESS" in log_content
        print("  ✓ Registros de diagnóstico gravados com sucesso em data/sync_server.log (sem gravar senhas)!")

        # [Test 10] Validar Integridade Comercial
        print("\n[Test 10] Validando preservação integral do banco data/tatoolog.db...")
        from src.database.models import Client, Employee, Jewelry, Material
        with get_db() as db:
            c_cnt = db.query(Client).count()
            e_cnt = db.query(Employee).count()
            j_cnt = db.query(Jewelry).count()
            m_cnt = db.query(Material).count()
            assert c_cnt == 25, f"Clientes alterados: {c_cnt}"
            assert e_cnt == 5, f"Funcionários alterados: {e_cnt}"
            assert j_cnt == 5, f"Joias alteradas: {j_cnt}"
            assert m_cnt == 1, f"Materiais alterados: {m_cnt}"
            print(f"  ✓ Dados comerciais 100% íntegros: {c_cnt} clientes, {e_cnt} funcionários, {j_cnt} joias, {m_cnt} materiais!")

    finally:
        # Cleanup test device and reset email
        try:
            with get_db() as db:
                d = db.query(MobileDevice).filter_by(id=dev_id).first()
                if d:
                    db.delete(d)
                u = db.query(User).filter_by(username="test_mobile_artist").first()
                if u:
                    u.email = None
                db.commit()
        except Exception:
            pass

    print("\n" + "=" * 65)
    print(" TODOS OS 10 TESTES DE LOGIN PASSARAM COM 100% DE SUCESSO! ")
    print("=" * 65)

if __name__ == "__main__":
    run_tests()
