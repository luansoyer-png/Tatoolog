"""
Automated Build Script for StudioManagerMobile.apk
Uses Android SDK Build-Tools 34.0.0 and JDK 17 to compile, dex, link, align and sign
the mobile Android application.
"""

import os
import sys
import ctypes
import shutil
import zipfile
import subprocess
from pathlib import Path


def get_short_path(long_path_str: str) -> str:
    """Convert Windows path to 8.3 short path to avoid CRT non-ASCII encoding issues in aapt2/javac."""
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


# Paths definition
PROJECT_ROOT = Path(__file__).resolve().parent
MOBILE_DIR = PROJECT_ROOT / "mobile_app"
BUILD_DIR = PROJECT_ROOT / "build" / "mobile"
DIST_MOBILE_DIR = PROJECT_ROOT / "dist" / "Mobile"
TATOOLOG_APK_DIR = PROJECT_ROOT / "tatoolog apk"

# Android SDK & JDK Paths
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
        print(f"[!] Error in {desc}:")
        print(res.stdout)
        print(res.stderr)
        sys.exit(1)
    return res.stdout


def build_apk():
    print("=" * 60)
    print(" BUILDING STUDIO MANAGER MOBILE APK ")
    print("=" * 60)

    # 1. Prepare directories
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    (BUILD_DIR / "gen").mkdir(exist_ok=True)
    (BUILD_DIR / "classes").mkdir(exist_ok=True)
    (BUILD_DIR / "dex").mkdir(exist_ok=True)
    DIST_MOBILE_DIR.mkdir(parents=True, exist_ok=True)
    TATOOLOG_APK_DIR.mkdir(parents=True, exist_ok=True)

    # Short paths for tools that need them
    s_mobile_dir = get_short_path(str(MOBILE_DIR))
    s_build_dir = get_short_path(str(BUILD_DIR))
    s_android_jar = get_short_path(str(ANDROID_JAR))
    s_res_dir = get_short_path(str(MOBILE_DIR / "res"))
    s_gen_dir = get_short_path(str(BUILD_DIR / "gen"))
    s_classes_dir = get_short_path(str(BUILD_DIR / "classes"))
    s_dex_dir = get_short_path(str(BUILD_DIR / "dex"))

    # 2. Compile resources with aapt2
    compiled_res = s_build_dir + "\\compiled_res.zip"
    cmd_compile_res = [
        str(AAPT2_EXE), "compile",
        "--dir", s_res_dir,
        "-o", compiled_res
    ]
    run_cmd(cmd_compile_res, "Compiling Android resources (aapt2 compile)")

    # 3. Link resources and generate R.java & unaligned apk
    unaligned_apk = s_build_dir + "\\unaligned.apk"
    manifest_xml = s_mobile_dir + "\\AndroidManifest.xml"
    assets_dir = s_mobile_dir + "\\assets"
    cmd_link = [
        str(AAPT2_EXE), "link",
        "-I", s_android_jar,
        compiled_res,
        "--manifest", manifest_xml,
        "-A", assets_dir,
        "-o", unaligned_apk,
        "--java", s_gen_dir,
        "--auto-add-overlay"
    ]
    run_cmd(cmd_link, "Linking resources & generating unaligned APK (aapt2 link)")

    # 4. Compile Java sources (R.java + MainActivity.java)
    r_java = s_gen_dir + "\\com\\studiomanager\\mobile\\R.java"
    main_activity_java = s_mobile_dir + "\\src\\com\\studiomanager\\mobile\\MainActivity.java"
    cmd_javac = [
        str(JAVAC_EXE),
        "-encoding", "UTF-8",
        "-cp", s_android_jar,
        "-d", s_classes_dir,
        r_java,
        main_activity_java
    ]
    run_cmd(cmd_javac, "Compiling Java sources (javac)")

    # 5. Pack compiled classes into classes.jar for D8 (preserves .class extension)
    classes_jar = BUILD_DIR / "classes.jar"
    classes_dir = BUILD_DIR / "classes"
    print(f"[*] Packaging .class files into {classes_jar.name}...")
    with zipfile.ZipFile(classes_jar, 'w') as zf:
        for c in classes_dir.rglob("*.class"):
            rel = c.relative_to(classes_dir)
            zf.write(c, arcname=str(rel).replace("\\", "/"))

    # Convert classes.jar to classes.dex using d8
    cmd_d8 = [
        "cmd.exe", "/c", str(D8_BAT),
        "--lib", s_android_jar,
        "--output", s_dex_dir,
        str(classes_jar)
    ]
    run_cmd(cmd_d8, "Converting classes to DEX bytecode (d8)")

    # 6. Inject classes.dex into unaligned.apk
    classes_dex = BUILD_DIR / "dex" / "classes.dex"
    print(f"[*] Packaging {classes_dex.name} into APK archive...")
    with zipfile.ZipFile(unaligned_apk, 'a') as apk_zip:
        apk_zip.write(classes_dex, arcname="classes.dex")

    # 7. Zipalign the APK
    aligned_apk = s_build_dir + "\\aligned.apk"
    cmd_zipalign = [
        str(ZIPALIGN_EXE),
        "-f", "-p", "4",
        unaligned_apk,
        aligned_apk
    ]
    run_cmd(cmd_zipalign, "Aligning APK (zipalign)")

    # 8. Create debug/release keystore if needed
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
    run_cmd(cmd_keytool, "Creating signing keystore (keytool)")

    # 9. Sign APK with apksigner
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
    run_cmd(cmd_sign, "Signing APK (apksigner)")

    # 10. Verify signature
    cmd_verify = [
        "cmd.exe", "/c", str(APKSIGNER_BAT),
        "verify",
        final_apk
    ]
    run_cmd(cmd_verify, "Verifying APK signature")

    # 11. Copy to target destination directories
    dist_apk = DIST_MOBILE_DIR / "StudioManagerMobile.apk"
    tatoolog_apk = TATOOLOG_APK_DIR / "StudioManagerMobile.apk"

    shutil.copy2(final_apk, dist_apk)
    shutil.copy2(final_apk, tatoolog_apk)

    apk_size_kb = tatoolog_apk.stat().st_size / 1024

    print("=" * 60)
    print(" APK BUILD SUCCESSFUL! ")
    print(f" Output 1: {tatoolog_apk} ({apk_size_kb:.1f} KB)")
    print(f" Output 2: {dist_apk} ({apk_size_kb:.1f} KB)")
    print("=" * 60)
    return str(tatoolog_apk)


if __name__ == "__main__":
    build_apk()
