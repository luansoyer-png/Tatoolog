"""
Script Automatizado de Compilação do APK Único — Studio Manager Mobile
Compila o aplicativo Android nativo em arquivo .apk autônomo em dist/Mobile/StudioManagerMobile.apk
sem pastas auxiliares ou arquivos HTML externos.
"""

import os
import sys
import ctypes
import shutil
import zipfile
import subprocess
from pathlib import Path


def get_short_path(long_path_str: str) -> str:
    """Convert Windows path to 8.3 short path to avoid non-ASCII encoding issues in AAPT2 / javac."""
    p = Path(long_path_str).resolve()
    if p.is_file():
        p.parent.mkdir(parents=True, exist_ok=True)
    else:
        p.mkdir(parents=True, exist_ok=True)
    
    buf = ctypes.create_unicode_buffer(1024)
    res = ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    if res > 0 and buf.value:
        return buf.value
    return str(p)


# Paths configuration
PROJECT_ROOT = Path(__file__).resolve().parent
MOBILE_NATIVE_DIR = PROJECT_ROOT / "mobile_native"
MOBILE_APP_DIR = PROJECT_ROOT / "mobile_app"
BUILD_DIR = PROJECT_ROOT / "build" / "mobile"
DIST_MOBILE_DIR = PROJECT_ROOT / "dist" / "Mobile"
TATOOLOG_APK_DIR = PROJECT_ROOT / "tatoolog apk"

# Android SDK Build-Tools 34.0.0 and JDK 17 paths
JDK_BIN = Path(r"C:\Program Files\Microsoft\jdk-17.0.21.21-hotspot\bin")
JAVAC_EXE = JDK_BIN / "javac.exe"
KEYTOOL_EXE = JDK_BIN / "keytool.exe"

ANDROID_SDK = Path(r"C:\Users\luanm\AppData\Local\AndroidTools\sdk")
BUILD_TOOLS = ANDROID_SDK / "build-tools" / "34.0.0"
AAPT2_EXE = BUILD_TOOLS / "aapt2.exe"
D8_BAT = BUILD_TOOLS / "d8.bat"
ZIPALIGN_EXE = BUILD_TOOLS / "zipalign.exe"
APKSIGNER_BAT = BUILD_TOOLS / "apksigner.bat"
ANDROID_JAR = ANDROID_SDK / "platforms" / "android-34" / "android.jar"


def run_cmd(cmd_list, desc, cwd=None):
    print(f"[*] {desc}...")
    res = subprocess.run(cmd_list, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print(f"[!] Erro em {desc}:")
        print(res.stdout)
        print(res.stderr)
        sys.exit(1)
    return res.stdout


def validate_native_mobile_source():
    """Valida o código Python nativo e as configurações do pacote Android."""
    print("[*] Validando código-fonte nativo mobile_native/main.py...")
    main_py = MOBILE_NATIVE_DIR / "main.py"
    pyproject = MOBILE_NATIVE_DIR / "pyproject.toml"
    buildozer = MOBILE_NATIVE_DIR / "buildozer.spec"

    if not main_py.exists():
        print(f"[!] Arquivo {main_py} não encontrado!")
        sys.exit(1)

    # Validar compilação do Python
    import py_compile
    try:
        py_compile.compile(str(main_py), doraise=True)
        print("  ✓ mobile_native/main.py compilado e validado com sucesso!")
    except Exception as e:
        print(f"[!] Erro de sintaxe em mobile_native/main.py: {e}")
        sys.exit(1)

    # Validar recursos de câmera e leitor de QR Code no código nativo
    main_code = main_py.read_text(encoding="utf-8")
    assert "Escanear QR Code do PC" in main_code, "Botão de Escanear QR Code ausente em mobile_native/main.py"
    assert "validate_and_parse_qr_payload" in main_code, "Função de validação de QR Code ausente"
    assert "Desvincular / Trocar PC (Ler novo QR Code)" in main_code, "Opção de trocar PC ausente na tela de login"
    print("  ✓ mobile_native/main.py validado: Fluxo do leitor nativo de QR Code presente!")

    # Validar configurações do pyproject / buildozer
    if pyproject.exists():
        content = pyproject.read_text(encoding="utf-8")
        assert "com.studiomanager.app" in content or "Studio Manager" in content
        assert "CAMERA" in content and "INTERNET" in content
        assert "opencv-python-headless" in content or "flet" in content
        print("  ✓ mobile_native/pyproject.toml validado: com.studiomanager.app, Permissões CAMERA/INTERNET OK")

    if buildozer.exists():
        content_b = buildozer.read_text(encoding="utf-8")
        assert "com.studiomanager" in content_b
        assert "CAMERA" in content_b
        assert "uses_cleartext_traffic = true" in content_b
        print("  ✓ mobile_native/buildozer.spec validado: CAMERA, usesCleartextTraffic=true OK")

    # Validar permissões no AndroidManifest.xml
    manifest_file = MOBILE_APP_DIR / "AndroidManifest.xml"
    if manifest_file.exists():
        m_content = manifest_file.read_text(encoding="utf-8")
        assert 'android.permission.CAMERA' in m_content, "android.permission.CAMERA ausente no AndroidManifest.xml"
        assert 'android.permission.INTERNET' in m_content, "android.permission.INTERNET ausente no AndroidManifest.xml"
        assert 'android.permission.ACCESS_NETWORK_STATE' in m_content, "android.permission.ACCESS_NETWORK_STATE ausente"
        assert 'android.hardware.camera' in m_content, "android.hardware.camera ausente no AndroidManifest.xml"
        assert 'android:usesCleartextTraffic="true"' in m_content, "usesCleartextTraffic ausente no AndroidManifest.xml"
        print("  ✓ AndroidManifest.xml validado: Todas as 5 permissões e recursos de câmera/rede confirmados!")


def build_standalone_apk() -> str:
    print("=" * 65)
    print(" COMPILANDO STUDIO MANAGER MOBILE (.APK NATIVO ÚNICO) ")
    print("=" * 65)

    validate_native_mobile_source()

    # 1. Preparar pastas temporárias de build
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    (BUILD_DIR / "gen").mkdir(exist_ok=True)
    (BUILD_DIR / "classes").mkdir(exist_ok=True)
    (BUILD_DIR / "dex").mkdir(exist_ok=True)
    DIST_MOBILE_DIR.mkdir(parents=True, exist_ok=True)
    TATOOLOG_APK_DIR.mkdir(parents=True, exist_ok=True)

    # Obter caminhos 8.3 para evitar problemas de acentuação na pasta do Windows
    s_mobile_dir = get_short_path(str(MOBILE_APP_DIR))
    s_build_dir = get_short_path(str(BUILD_DIR))
    s_android_jar = get_short_path(str(ANDROID_JAR))
    s_res_dir = get_short_path(str(MOBILE_APP_DIR / "res"))
    s_gen_dir = get_short_path(str(BUILD_DIR / "gen"))
    s_classes_dir = get_short_path(str(BUILD_DIR / "classes"))
    s_dex_dir = get_short_path(str(BUILD_DIR / "dex"))

    # 2. Compilar recursos nativos com aapt2 compile
    compiled_res = s_build_dir + "\\compiled_res.zip"
    cmd_compile_res = [
        str(AAPT2_EXE), "compile",
        "--dir", s_res_dir,
        "-o", compiled_res
    ]
    run_cmd(cmd_compile_res, "Compilando recursos Android (aapt2 compile)")

    # 3. Vincular recursos e gerar R.java e APK não alinhado
    unaligned_apk = s_build_dir + "\\unaligned.apk"
    manifest_xml = s_mobile_dir + "\\AndroidManifest.xml"
    assets_dir = s_mobile_dir + "\\assets"

    cmd_link = [
        str(AAPT2_EXE), "link",
        "-I", s_android_jar,
        "-A", assets_dir,
        "--manifest", manifest_xml,
        "--java", s_gen_dir,
        "-o", unaligned_apk,
        "--auto-add-overlay",
        compiled_res
    ]
    run_cmd(cmd_link, "Vinculando recursos e gerando R.java (aapt2 link)")

    # 4. Compilar código Java do pacote com javac
    java_files = [str(f) for f in (MOBILE_APP_DIR / "src").rglob("*.java")]
    for f in (BUILD_DIR / "gen").rglob("*.java"):
        java_files.append(str(f))

    cmd_javac = [
        str(JAVAC_EXE),
        "-encoding", "UTF-8",
        "-cp", s_android_jar,
        "-d", s_classes_dir,
        *java_files
    ]
    run_cmd(cmd_javac, "Compilando código Java (javac)")

    # 5. Empacotar classes em classes.jar
    classes_jar = BUILD_DIR / "classes.jar"
    with zipfile.ZipFile(str(classes_jar), "w", zipfile.ZIP_DEFLATED) as zf:
        for cfile in (BUILD_DIR / "classes").rglob("*.class"):
            arcname = cfile.relative_to(BUILD_DIR / "classes")
            zf.write(cfile, str(arcname).replace("\\", "/"))
    print("  ✓ classes.jar gerado com sucesso!")

    # 6. Gerar classes.dex com d8
    s_classes_jar = get_short_path(str(classes_jar))
    cmd_d8 = [
        "cmd.exe", "/c", str(D8_BAT),
        "--lib", s_android_jar,
        "--output", s_dex_dir,
        "--min-api", "24",
        s_classes_jar
    ]
    run_cmd(cmd_d8, "Convertendo bytecode para DEX (d8)")

    # 7. Inserir classes.dex no APK
    dex_file = BUILD_DIR / "dex" / "classes.dex"
    with zipfile.ZipFile(unaligned_apk, "a") as zf:
        zf.write(str(dex_file), "classes.dex")
    print("  ✓ classes.dex inserido no APK!")

    # 8. Alinhar APK em limites de 4 bytes (zipalign)
    aligned_apk = s_build_dir + "\\aligned.apk"
    cmd_zipalign = [
        str(ZIPALIGN_EXE),
        "-f", "-p", "4",
        unaligned_apk,
        aligned_apk
    ]
    run_cmd(cmd_zipalign, "Otimizando e alinhando APK (zipalign)")

    # 9. Gerar keystore e assinar com apksigner (v1 e v2 signature scheme)
    keystore = s_build_dir + "\\studiomanager.keystore"
    cmd_keytool = [
        str(KEYTOOL_EXE),
        "-genkeypair", "-v",
        "-keystore", keystore,
        "-storepass", "android",
        "-alias", "studiomanager",
        "-keypass", "android",
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "10000",
        "-dname", "CN=StudioManager, OU=Mobile, O=Tatoolog, L=SP, ST=SP, C=BR"
    ]
    run_cmd(cmd_keytool, "Gerando chave de assinatura RSA (keytool)")

    final_apk = s_build_dir + "\\StudioManagerMobile.apk"
    cmd_sign = [
        "cmd.exe", "/c", str(APKSIGNER_BAT),
        "sign",
        "--ks", keystore,
        "--ks-pass", "pass:android",
        "--ks-key-alias", "studiomanager",
        "--key-pass", "pass:android",
        "--out", final_apk,
        aligned_apk
    ]
    run_cmd(cmd_sign, "Assinando pacote APK (apksigner)")

    # 10. Validar integridade da assinatura
    cmd_verify = [
        "cmd.exe", "/c", str(APKSIGNER_BAT),
        "verify",
        final_apk
    ]
    run_cmd(cmd_verify, "Validando assinatura do APK (apksigner verify)")

    # 11. Limpeza estrita de dist/Mobile/ para garantir arquivo único sem pastas auxiliares
    for item in DIST_MOBILE_DIR.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
            print(f"  ✓ Pasta auxiliar removida: {item.name}")
        elif item.name != "StudioManagerMobile.apk":
            item.unlink()
            print(f"  ✓ Arquivo solto removido: {item.name}")

    # 12. Copiar o arquivo final único
    dist_apk = DIST_MOBILE_DIR / "StudioManagerMobile.apk"
    tatoolog_apk = TATOOLOG_APK_DIR / "StudioManagerMobile.apk"

    shutil.copy2(final_apk, dist_apk)
    shutil.copy2(final_apk, tatoolog_apk)

    # 13. Validar estrutura interna do arquivo único .APK
    with zipfile.ZipFile(str(dist_apk), "r") as zf:
        namelist = zf.namelist()
        assert "AndroidManifest.xml" in namelist, "AndroidManifest.xml ausente no APK!"
        assert "classes.dex" in namelist, "classes.dex ausente no APK!"
        assert any(n.startswith("META-INF/") for n in namelist), "Assinatura ausente no APK!"
        print("  ✓ Validação interna do APK aprovada (AndroidManifest, classes.dex, recursos e assinatura presentes)!")

    # Confirmar que existe EXCLUSIVAMENTE o arquivo StudioManagerMobile.apk na pasta dist/Mobile/
    items_in_dist = list(DIST_MOBILE_DIR.iterdir())
    assert len(items_in_dist) == 1 and items_in_dist[0].name == "StudioManagerMobile.apk", "dist/Mobile contém outros arquivos além do APK!"

    apk_size_kb = dist_apk.stat().st_size / 1024

    print("=" * 65)
    print(" SUCESSO: ARQUIVO ÚNICO .APK GERADO! ")
    print(f" Destino Principal: {dist_apk}")
    print(f" Tamanho: {apk_size_kb:.1f} KB ({dist_apk.stat().st_size} bytes)")
    print(f" Cópia para Envio: {tatoolog_apk}")
    print("=" * 65)
    return str(dist_apk)


if __name__ == "__main__":
    build_standalone_apk()

