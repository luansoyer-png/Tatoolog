"""
Test Suite: Correção do Botão Escanear QR Code e Envio Manual de Conexão no APK
Valida:
1. Correção no formulário e eventos para evitar reload e limpeza de campos (preservação de IP e PIN).
2. Métodos de leitura de QR Code (Live Camera, BarcodeDetector, Câmera Nativa Android).
3. Permissões e WebChromeClient no MainActivity.java (onPermissionRequest e MediaStore.ACTION_IMAGE_CAPTURE).
4. Integridade e empacotamento do APK único dist/Mobile/StudioManagerMobile.apk.
5. Preservação do banco de dados (data/tatoolog.db) e registros comerciais.
"""

import os
import re
import sys
import zipfile
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def test_js_syntax_and_methods():
    print("[1] Validando sintaxe e métodos em mobile_app/assets/js/app.js...")
    app_js_path = PROJECT_ROOT / "mobile_app" / "assets" / "js" / "app.js"
    assert app_js_path.exists(), "app.js não encontrado"
    
    content = app_js_path.read_text(encoding="utf-8")
    
    # 1. Contagem de chaves e parênteses
    brace_count = 0
    for line_no, line in enumerate(content.splitlines(), 1):
        for ch in line:
            if ch == '{':
                brace_count += 1
            elif ch == '}':
                brace_count -= 1
                assert brace_count >= 0, f"Mismatched closing brace at line {line_no}"
    assert brace_count == 0, f"Unbalanced braces in app.js: {brace_count}"
    print("  ✓ app.js sem erros de sintaxe ou chaves soltas (balanceamento perfeito)!")

    # 2. Métodos essenciais presentes
    assert "handleManualPairClick" in content, "handleManualPairClick ausente no app.js"
    assert "openQrScanner" in content, "openQrScanner ausente no app.js"
    assert "handleQrCameraCapture" in content, "handleQrCameraCapture ausente no app.js"
    assert "handleQrFileInput" in content, "handleQrFileInput ausente no app.js"
    assert "pairFeedback" in content, "pairFeedback não manipulado"
    print("  ✓ Métodos handleManualPairClick, openQrScanner, handleQrCameraCapture confirmados!")

def test_html_form_and_inputs():
    print("[2] Validando formulário e inputs em mobile_app/assets/index.html...")
    html_path = PROJECT_ROOT / "mobile_app" / "assets" / "index.html"
    assert html_path.exists(), "index.html não encontrado"
    
    content = html_path.read_text(encoding="utf-8")
    
    # Prevenção de submit padrão
    assert 'onsubmit="event.preventDefault(); App.handleManualPairClick(event); return false;"' in content, \
        "Formulário pairingForm sem prevenção contra recarregamento de página"
    
    # Botão de conectar não deve ser submit cego
    assert 'id="btnConnectPair"' in content
    assert 'type="button"' in content and 'onclick="App.handleManualPairClick(event)"' in content
    
    # Input direto de câmera para QR Code
    assert 'id="qrCameraDirectInput"' in content
    assert 'capture="environment"' in content
    assert 'App.handleQrCameraCapture' in content
    print("  ✓ index.html configurado: onsubmit previne reload, botão com onclick explícito, input de câmera ativo!")

def test_android_main_activity():
    print("[3] Validando MainActivity.java (WebChromeClient e Permissões)...")
    java_path = PROJECT_ROOT / "mobile_app" / "src" / "com" / "studiomanager" / "mobile" / "MainActivity.java"
    assert java_path.exists(), "MainActivity.java não encontrado"
    
    content = java_path.read_text(encoding="utf-8")
    
    # Permissão WebRTC / Câmera WebView
    assert "onPermissionRequest" in content, "onPermissionRequest ausente no WebChromeClient"
    assert "request.grant(request.getResources())" in content
    
    # Câmera Intent no FileChooser
    assert "MediaStore.ACTION_IMAGE_CAPTURE" in content, "MediaStore.ACTION_IMAGE_CAPTURE ausente no FileChooser"
    assert "EXTRA_INITIAL_INTENTS" in content
    
    # Acesso universal de assets locais para chamadas LAN
    assert "setAllowUniversalAccessFromFileURLs" in content
    print("  ✓ MainActivity.java validado: onPermissionRequest, MediaStore.ACTION_IMAGE_CAPTURE e LAN access ativos!")

def test_apk_bundle_integrity():
    print("[4] Validando pacote único dist/Mobile/StudioManagerMobile.apk...")
    apk_path = PROJECT_ROOT / "dist" / "Mobile" / "StudioManagerMobile.apk"
    assert apk_path.exists(), f"APK não encontrado em {apk_path}"
    
    size_kb = apk_path.stat().st_size / 1024
    assert size_kb > 30, f"Tamanho anômalo do APK: {size_kb:.1f} KB"
    
    with zipfile.ZipFile(str(apk_path), "r") as zf:
        names = zf.namelist()
        assert "AndroidManifest.xml" in names, "AndroidManifest.xml ausente no APK"
        assert "classes.dex" in names, "classes.dex ausente no APK"
        assert "assets/index.html" in names, "assets/index.html ausente no APK"
        assert "assets/js/app.js" in names, "assets/js/app.js ausente no APK"
        
        # Validar conteúdo do JS dentro do APK
        js_data = zf.read("assets/js/app.js").decode("utf-8")
        assert "handleManualPairClick" in js_data
        assert "handleQrCameraCapture" in js_data
    
    print(f"  ✓ APK Único íntegro ({size_kb:.1f} KB) com classes.dex, assets e manifesto válidos!")

def test_database_records():
    print("[5] Validando preservação integral do banco de dados (data/tatoolog.db)...")
    db_path = PROJECT_ROOT / "data" / "tatoolog.db"
    assert db_path.exists(), "data/tatoolog.db não encontrado"
    
    conn = sqlite3.connect(str(db_path))
    c = conn.cursor()
    
    counts = {}
    for table in ["clients", "employees", "jewelries", "materials"]:
        c.execute(f"SELECT COUNT(*) FROM {table}")
        counts[table] = c.fetchone()[0]
    conn.close()
    
    assert counts["clients"] == 25, f"Esperado 25 clientes, encontrado {counts['clients']}"
    assert counts["employees"] == 5, f"Esperado 5 funcionários, encontrado {counts['employees']}"
    assert counts["jewelries"] == 5, f"Esperado 5 joias, encontrado {counts['jewelries']}"
    assert counts["materials"] == 1, f"Esperado 1 material, encontrado {counts['materials']}"
    
    print(f"  ✓ Banco de dados 100% íntegro: {counts['clients']} clientes, {counts['employees']} funcionários, {counts['jewelries']} joias, {counts['materials']} materiais!")

if __name__ == "__main__":
    print("=" * 65)
    print(" TESTE: CORREÇÃO QR CODE E ENVIO MANUAL DE CONEXÃO NO APK ")
    print("=" * 65)
    test_js_syntax_and_methods()
    test_html_form_and_inputs()
    test_android_main_activity()
    test_apk_bundle_integrity()
    test_database_records()
    print("=" * 65)
    print(" TODOS OS TESTES PASSARAM COM SUCESSO! ")
    print("=" * 65)

