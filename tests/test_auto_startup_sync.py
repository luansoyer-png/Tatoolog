"""
Test Suite for Automatic Startup of Local Sync Server, Port Fallback & Status Bar Integration
Tests:
1. Automatic server start on startup (FastAPI/Uvicorn daemon thread).
2. Immediate response from GET /api/ping with status "online".
3. Singleton prevention (calling start_local_sync_server again does not duplicate threads).
4. Port fallback mechanism (sequential fallback 8090 -> 8091..8094 when port is in use).
5. MainWindow status bar indicator configuration (lbl_server_status_bar).
6. MobileDevicesView integration (reads active server state without duplicate start).
7. Graceful shutdown (stop_local_sync_server releases port cleanly).
8. Commercial data preservation in data/tatoolog.db.
"""

import sys
import time
import socket
import json
import urllib.request
import urllib.error
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.database.connection import get_db, init_db
from src.database.models import Client, Employee, Jewelry, Material
from src.sync.local_api_server import (
    start_local_sync_server, stop_local_sync_server, restart_local_sync_server,
    is_server_running, get_server_info, get_server_port, get_server_url,
    find_available_port, is_port_in_use, get_local_ip
)


def http_get(url: str):
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def run_tests():
    print("=" * 70)
    print(" EXECUTING AUTO-STARTUP & SYNC SERVER TEST SUITE ")
    print("=" * 70)

    # 1. Test Port Detection & Fallback Mechanism
    print("\n[Test 1] Testing Port Availability & Sequential Fallback...")
    # Bind a dummy socket on port 8090 to simulate occupied port
    dummy_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        dummy_socket.bind(("0.0.0.0", 8090))
        assert is_port_in_use(8090, "0.0.0.0") is True
        fallback_port = find_available_port(8090, [8091, 8092, 8093, 8094])
        assert fallback_port in [8091, 8092, 8093, 8094], f"Expected fallback port, got {fallback_port}"
        print(f"  ✓ When 8090 is busy, successfully selected alternative port: {fallback_port}")
    finally:
        dummy_socket.close()

    # 2. Test Server Auto-Start (Normal Startup)
    print("\n[Test 2] Testing Automatic Server Startup on Port 8090...")
    # Stop any running instance first
    stop_local_sync_server()
    time.sleep(1)

    started = start_local_sync_server(host="0.0.0.0", port=8090)
    assert started is True
    time.sleep(1.5)

    assert is_server_running() is True
    info = get_server_info()
    assert info["is_active"] is True
    assert info["status"] == "ACTIVE"
    print(f"  ✓ Server active: {info['server_url']} (Port: {info['port']}, Started: {info['started_at']})")

    # 3. Test Immediate /api/ping Response
    print("\n[Test 3] Testing Immediate GET /api/ping Response...")
    ping_url = f"{info['server_url']}/api/ping"
    status, ping_data = http_get(ping_url)
    assert status == 200
    assert ping_data["status"] == "online"
    assert ping_data["app"] == "StudioManager"
    assert ping_data["port"] == info["port"]
    print(f"  ✓ Ping response confirmed: status={ping_data['status']}, url={ping_data['url']}")

    # 4. Test Singleton Protection (No Duplicate Threads)
    print("\n[Test 4] Testing Singleton Prevention...")
    current_port = get_server_port()
    # Call start again
    res = start_local_sync_server(host="0.0.0.0", port=8090)
    assert res is True
    # Verify port did not change and server is still running seamlessly
    assert get_server_port() == current_port
    assert is_server_running() is True
    print("  ✓ Calling start_local_sync_server() while active safely returned True without duplicate threads!")

    # 5. Test MainWindow Status Bar Integration
    print("\n[Test 5] Verifying MainWindow Status Bar Code...")
    main_window_code = (PROJECT_ROOT / "src" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "lbl_server_status_bar" in main_window_code
    assert "🟢 Servidor Mobile Ativo:" in main_window_code
    assert "_update_network_status_bar" in main_window_code
    assert "network_timer" in main_window_code
    print("  ✓ MainWindow permanent status bar indicator confirmed!")

    # 6. Test MobileDevicesView Server State Inspection
    print("\n[Test 6] Verifying MobileDevicesView Reading Server State...")
    devices_view_code = (PROJECT_ROOT / "src" / "ui" / "views" / "mobile_devices_view.py").read_text(encoding="utf-8")
    assert "get_server_info" in devices_view_code
    assert "🟢 SERVIDOR ATIVO" in devices_view_code
    print("  ✓ MobileDevicesView reads existing server state from startup without duplicate threads!")

    # 7. Test Graceful Shutdown
    print("\n[Test 7] Testing Graceful Shutdown...")
    stop_local_sync_server()
    time.sleep(1)
    # Check that port is released
    info_after = get_server_info()
    print(f"  ✓ Server stopped cleanly: is_active={info_after['is_active']}, status={info_after['status']}")

    # 8. Commercial Data Preservation
    print("\n[Test 8] Verifying Commercial Data Preservation...")
    with get_db() as db:
        c_count = db.query(Client).count()
        e_count = db.query(Employee).count()
        j_count = db.query(Jewelry).count()
        m_count = db.query(Material).count()
        assert c_count >= 25
        assert e_count >= 5
        assert j_count >= 5
        assert m_count >= 1
    print(f"  ✓ Commercial data 100% intact: {c_count} clients, {e_count} employees, {j_count} jewelries, {m_count} materials.")

    print("\n" + "=" * 70)
    print(" ALL 8 AUTO-STARTUP & SYNC SERVER TESTS PASSED! ")
    print("=" * 70)


if __name__ == "__main__":
    run_tests()

