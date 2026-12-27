# -*- coding: utf-8 -*-
"""Build Windows standalone StorCLI_GUI.exe via PyInstaller.

Usage:
    python tools/build_windows.py
    python tools/build_windows.py --deploy   # also copy dist/StorCLI_GUI.exe to project root
"""

import argparse
import base64
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from storcli_gui_pkg.constants import APP_ICON_B64, APP_TITLE, APP_VERSION  # noqa: E402


def parse_version_tuple(version_text):
    parts = []
    for token in str(version_text).split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])


def write_version_file(path, version_text):
    v = parse_version_tuple(version_text)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v},
    prodvers={v},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '080404B0',
          [
            StringStruct('CompanyName', 'Windy He'),
            StringStruct('FileDescription', 'StorCLI GUI - Broadcom RAID management GUI'),
            StringStruct('FileVersion', '{version_text}'),
            StringStruct('InternalName', 'StorCLI_GUI'),
            StringStruct('LegalCopyright', 'Made By Windy He'),
            StringStruct('OriginalFilename', 'StorCLI_GUI.exe'),
            StringStruct('ProductName', '{APP_TITLE}'),
            StringStruct('ProductVersion', '{version_text}'),
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [0x0804, 1200])])
  ]
)
"""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def build(deploy=False, clean_work=False):
    build_dir = os.path.join(ROOT, "build")
    dist_dir = os.path.join(ROOT, "dist")
    os.makedirs(build_dir, exist_ok=True)
    os.makedirs(dist_dir, exist_ok=True)

    ico_path = os.path.join(build_dir, "StorCLI_GUI.ico")
    with open(ico_path, "wb") as fh:
        fh.write(base64.b64decode(APP_ICON_B64))

    version_file = os.path.join(build_dir, "version_info.txt")
    write_version_file(version_file, APP_VERSION)

    version_text_file = os.path.join(build_dir, "app-version.txt")
    with open(version_text_file, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"{APP_VERSION}\n")

    entry_script = os.path.join(ROOT, "storcli_gui.py")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--uac-admin",
        "--name", "StorCLI_GUI",
        "--icon", ico_path,
        "--version-file", version_file,
        "--distpath", dist_dir,
        "--workpath", build_dir,
        "--specpath", build_dir,
        "--paths", ROOT,
        "--collect-submodules", "storcli_gui_pkg",
    ]
    license_path = os.path.join(ROOT, "LICENSE")
    if os.path.isfile(license_path):
        cmd.extend(["--add-data", f"{license_path};."])
    cmd.append(entry_script)

    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)

    output_exe = os.path.join(dist_dir, "StorCLI_GUI.exe")
    if not os.path.isfile(output_exe):
        raise FileNotFoundError(f"Expected output not found: {output_exe}")

    size_mb = os.path.getsize(output_exe) / (1024 * 1024)
    digest = sha256_file(output_exe)
    print(f"Built: {output_exe} ({size_mb:.2f} MB)")
    print(f"SHA256: {digest}")

    if deploy:
        target_exe = os.path.join(ROOT, "StorCLI_GUI.exe")
        shutil.copy2(output_exe, target_exe)
        print(f"Deployed to: {target_exe}")

    if clean_work:
        shutil.rmtree(build_dir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Build StorCLI_GUI.exe for Windows.")
    parser.add_argument(
        "--deploy", action="store_true",
        help="Copy dist/StorCLI_GUI.exe to project root StorCLI_GUI.exe.")
    parser.add_argument(
        "--clean-work", action="store_true",
        help="Remove temporary build/ directory after packaging.")
    args = parser.parse_args()
    build(deploy=args.deploy, clean_work=args.clean_work)


if __name__ == "__main__":
    main()
