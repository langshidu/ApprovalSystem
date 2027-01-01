"""Run with Python 3, JDK 17+ and Android SDK 35 to make the demo APK."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parent
sdk = Path(os.environ["ANDROID_HOME"]).resolve()
tools = sdk / "build-tools" / "35.0.0"
if not tools.exists():
    tools = sdk / "build-tools" / "android-15"
platform = sdk / "platforms/android-35/android.jar"
apk = root / "approval.apk"
key = root / ".debug.keystore"


def run(*args):
    subprocess.run(args, check=True, cwd=work)


with tempfile.TemporaryDirectory() as work:
    # aapt2 在 Windows 下使用相对路径，兼容中文目录。
    shutil.copytree(root / "res", Path(work) / "res")
    shutil.copy(root / "AndroidManifest.xml", work)
    shutil.copy(platform, work)
    run(tools / "aapt2", "compile", "--dir", "res", "-o", "res.zip")
    run(
        tools / "aapt2",
        "link",
        "-I",
        "android.jar",
        "--manifest",
        "AndroidManifest.xml",
        "-o",
        "app.apk",
        "res.zip",
    )
    run(
        "javac",
        "-encoding",
        "UTF-8",
        "--release",
        "8",
        "-cp",
        platform,
        "-d",
        ".",
        root / "MainActivity.java",
    )
    run(
        "java",
        "-cp",
        tools / "lib/d8.jar",
        "com.android.tools.r8.D8",
        "--min-api",
        "29",
        "--lib",
        platform,
        *Path(work).rglob("*.class"),
    )
    with ZipFile(Path(work) / "app.apk", "a") as app:
        app.write(Path(work) / "classes.dex", "classes.dex")
    run(tools / "zipalign", "-f", "4", "app.apk", "aligned.apk")
    if not key.exists():
        run(
            "keytool",
            "-genkeypair",
            "-keystore",
            key,
            "-storepass",
            "android",
            "-keypass",
            "android",
            "-alias",
            "debug",
            "-keyalg",
            "RSA",
            "-validity",
            "3650",
            "-dname",
            "CN=Android Debug",
        )
    signer = ["java", "-jar", tools / "lib/apksigner.jar"]
    run(
        *signer,
        "sign",
        "--ks",
        key,
        "--ks-pass",
        "pass:android",
        "--v4-signing-enabled",
        "false",
        "--out",
        apk,
        "aligned.apk",
    )
    run(*signer, "verify", "--verbose", apk)
