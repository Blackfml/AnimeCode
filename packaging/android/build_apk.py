#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
PROJECT = PACKAGING.parents[1]
sys.path.insert(0, str(PROJECT / "src"))

from zencode_opencode_web import patch_bun_app_archive

BUILD = PACKAGING / "build"
RES = PACKAGING / "res"
SRC_JAVA = PACKAGING / "src"
MANIFEST = PACKAGING / "AndroidManifest.xml"
DIST = PROJECT / "dist"
OUTPUT = DIST / "ZenCode.apk"
VERSION_CODE = 56
VERSION_NAME = "1.0.55"
TERMUX_PREFIX = Path(os.environ.get("PREFIX") or sys.prefix)
HOME = Path.home()

PYTHON_LIBS = (
    "libpython3.14.so",
    "libandroid-support.so",
    "libandroid-posix-semaphore.so",
    "libssl.so.3",
    "libcrypto.so.3",
    "libsqlite3.so",
    "libbz2.so.1.0",
    "libexpat.so.1",
    "libffi.so",
    "libgdbm.so",
    "libgdbm_compat.so",
    "liblzma.so.5",
    "libncursesw.so.6",
    "libpanelw.so.6",
    "libreadline.so.8",
    "libz.so.1",
    "libzstd.so.1",
    "libc++_shared.so",
    "libicuuc.so.79",
    "libicui18n.so.79",
    "libicudata.so.79",
)

STDLIB_EXCLUDE = {
    "__pycache__",
    "site-packages",
    "test",
    "tests",
    "idlelib",
    "tkinter",
    "turtledemo",
    "ensurepip",
    "pydoc_data",
}

TOOL_BINARIES = (
    "bin/bash",
    "bin/sh",
    "bin/git",
    "bin/rg",
    "bin/curl",
    "bin/ssh",
    "bin/ssh-keygen",
    "bin/ssh-agent",
    "bin/ssh-add",
    "bin/scp",
    "bin/sftp",
    "bin/ssh-keyscan",
    "bin/grep",
    "bin/sed",
    "bin/find",
    "bin/xargs",
    "bin/diff",
    "bin/tar",
    "bin/gzip",
    "bin/xz",
    "bin/less",
    "bin/awk",
)

GIT_CORE_SCRIPTS = (
    "git-submodule",
    "git-sh-setup",
    "git-sh-i18n",
    "git-merge-one-file",
    "git-merge-octopus",
    "git-merge-resolve",
    "git-mergetool",
    "git-mergetool--lib",
    "git-difftool--helper",
    "git-filter-branch",
    "git-request-pull",
    "git-web--browse",
    "git-subtree",
    "git-quiltimport",
    "git-gui--askyesno",
)

GIT_CORE_BINARIES = (
    "git-remote-http",
    "git-sh-i18n--envsubst",
)

SYSTEM_LIBS = {
    "libc.so",
    "libm.so",
    "libdl.so",
    "liblog.so",
    "libandroid.so",
    "libstdc++.so",
    "libc++.so",
}

OPENCODE_EXCLUDE_FILES = {
    "libopentui-2m1sz0ec.so",
    "libopentui-9hb4mmc1.dylib",
    "libopentui-af5h9eeb.dylib",
    "libopentui-cztwkj81.so",
    "libopentui-zz801m1w.so",
    "opentui-171fh4fc.dll",
    "opentui-k1063mjr.dll",
}

DEFAULT_CONFIG = {
    "$schema": "https://opencode.ai/config.json",
    "model": "opencode/deepseek-v4.1-flash-free",
    "default_agent": "ayron",
    "permissions": [
        {"action": "shell", "resource": "*", "effect": "ask"},
    ],
}


def run(argv: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(str(a) for a in argv))
    subprocess.run([str(a) for a in argv], cwd=str(cwd) if cwd else None, check=True)


def which_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"Ferramenta ausente: {name}")
    return found


def find_android_jar() -> Path:
    candidates = []
    for env_name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value) / "platforms/android-35/android.jar")
    candidates.extend(
        [
            HOME / "android-toolchain/android-sdk/platforms/android-35/android.jar",
            TERMUX_PREFIX
            / "var/lib/proot-distro/containers/ubuntu/rootfs/root/android-sdk/platforms/android-35/android.jar",
            TERMUX_PREFIX
            / "var/lib/proot-distro/containers/ubuntu/rootfs/root/toolchain/p35/android-35/android.jar",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit("android.jar (API 35) não encontrado")


def add_file(zf: zipfile.ZipFile, seen: set[str], src: Path, arcname: str) -> None:
    if arcname in seen:
        return
    if not src.exists():
        raise SystemExit(f"Arquivo ausente: {src}")
    if src.is_symlink():
        src = src.resolve()
    if not src.is_file():
        raise SystemExit(f"Não é arquivo: {src}")
    zf.write(src, arcname)
    seen.add(arcname)


def add_tree(zf: zipfile.ZipFile, seen: set[str], root: Path, arcprefix: str,
             exclude_dirs: set[str] | None = None, exclude_files: set[str] | None = None) -> None:
    exclude_dirs = exclude_dirs or set()
    exclude_files = exclude_files or set()
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in exclude_dirs)
        current_path = Path(current)
        rel = current_path.relative_to(root)
        for name in sorted(files):
            if name in exclude_files or name.endswith(".pyc"):
                continue
            src = current_path / name
            if src.is_symlink():
                src = src.resolve()
            arc = str(Path(arcprefix) / rel / name) if str(rel) != "." else str(Path(arcprefix) / name)
            add_file(zf, seen, src, arc.replace(os.sep, "/"))


def add_bytes(zf: zipfile.ZipFile, seen: set[str], arcname: str, data: bytes) -> None:
    if arcname in seen:
        return
    info = zipfile.ZipInfo(arcname)
    info.date_time = (2020, 1, 1, 0, 0, 0)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100755 << 16
    zf.writestr(info, data)
    seen.add(arcname)


def rewrite_script_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if data.startswith(b"#!"):
        line, sep, rest = data.partition(b"\n")
        for root in dict.fromkeys((TERMUX_PREFIX, Path("/data/data/com.termux/files/usr"))):
            prefix = b"#!" + str(root).encode("utf-8")
            if line.startswith(prefix + b"/bin/"):
                line = b"#!/system/bin/" + line[len(prefix) + 5:]
                break
        else:
            if line.strip() == b"#!/bin/sh":
                line = b"#!/system/bin/sh"
        data = line + sep + rest
    return data


def needed_libs(path: Path) -> list[str]:
    readelf = which_tool("readelf")
    out = subprocess.check_output([readelf, "-d", str(path)], text=True)
    return re.findall(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]", out)


def collect_library_deps(binaries: list[Path]) -> list[Path]:
    libmap: dict[str, Path] = {}
    libdir = TERMUX_PREFIX / "lib"
    for entry in sorted(libdir.iterdir()):
        if entry.is_file() or entry.is_symlink():
            libmap.setdefault(entry.name, entry)
    queue: list[str] = []
    for binary in binaries:
        queue.extend(needed_libs(binary))
    seen: set[str] = set()
    result: list[Path] = []
    while queue:
        name = queue.pop(0)
        if name in seen or name in SYSTEM_LIBS or name in PYTHON_LIBS:
            continue
        path = libmap.get(name)
        if path is None:
            raise SystemExit(f"Biblioteca ausente para ferramenta: {name}")
        seen.add(name)
        result.append(path)
        queue.extend(needed_libs(path.resolve()))
    return sorted(result, key=lambda p: p.name)


def build_runtime_zip(destination: Path) -> None:
    seen: set[str] = set()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        add_file(zf, seen, TERMUX_PREFIX / "bin/python3.14", "usr/bin/python3.14")
        for lib in PYTHON_LIBS:
            add_file(zf, seen, TERMUX_PREFIX / "lib" / lib, f"usr/lib/{lib}")
        add_tree(
            zf,
            seen,
            TERMUX_PREFIX / "lib/python3.14",
            "usr/lib/python3.14",
            exclude_dirs=STDLIB_EXCLUDE,
        )
        psutil_src = TERMUX_PREFIX / "lib/python3.14/site-packages/psutil"
        if psutil_src.is_dir():
            add_tree(
                zf,
                seen,
                psutil_src,
                "usr/lib/python3.14/site-packages/psutil",
                exclude_dirs={"__pycache__"},
            )
        cert = TERMUX_PREFIX / "etc/tls/cert.pem"
        if cert.is_file():
            add_file(zf, seen, cert, "usr/etc/tls/cert.pem")
        pty = TERMUX_PREFIX / "lib/opencode1/pty"
        if pty.is_dir():
            add_tree(zf, seen, pty, "usr/lib/opencode1/pty")

        add_file(zf, seen, TERMUX_PREFIX / "bin/bun", "usr/bin/bun")
        opencode_lib = TERMUX_PREFIX / "lib/opencode"
        archive_paths = sorted(opencode_lib.glob("bun-app-archive-*.bin")) if opencode_lib.is_dir() else []
        archive_names = {path.name for path in archive_paths}
        add_tree(
            zf,
            seen,
            opencode_lib,
            "usr/lib/opencode",
            exclude_dirs={"__pycache__"},
            exclude_files=OPENCODE_EXCLUDE_FILES | archive_names,
        )
        for archive in archive_paths:
            add_bytes(
                zf,
                seen,
                f"usr/lib/opencode/{archive.name}",
                patch_bun_app_archive(archive.read_bytes()),
            )

        version = "2.5.1"
        package_json = TERMUX_PREFIX / "lib/opencode/package.json"
        if package_json.is_file():
            try:
                version = json.loads(package_json.read_text(encoding="utf-8")).get("version") or version
            except Exception:
                pass
        wrapper = (
            "#!/system/bin/sh\n"
            'case "$0" in */*) BIN="${0%/*}" ;; *) BIN="." ;; esac\n'
            'ROOT="${BIN%/*}"\n'
            'export LD_LIBRARY_PATH="$ROOT/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\n'
            f'exec "$ROOT/bin/bun" --smol --no-install --no-env-file --no-warnings '
            f'--config="$ROOT/lib/opencode/bunfig.toml" '
            f'--user-agent="opencode/latest/{version}/cli" '
            '"$ROOT/lib/opencode/index.js" "$@"\n'
        )
        zf.writestr("usr/bin/opencode", wrapper)
        seen.add("usr/bin/opencode")

        add_tree(
            zf,
            seen,
            PROJECT / "src",
            "ZenCode/src",
            exclude_dirs={"__pycache__"},
        )
        for name in ("mobile", "pt", "branding", "android", "marketplace"):
            folder = PROJECT / "assets" / name
            if folder.is_dir():
                add_tree(zf, seen, folder, f"ZenCode/assets/{name}")
        for name in (
            "aether-android-arm64",
            "aether-android.sha256",
            "usque-android-arm64",
            "usque-android.sha256",
        ):
            add_file(zf, seen, PROJECT / "assets" / name, f"ZenCode/assets/{name}")

        tool_paths: list[Path] = []
        for rel in TOOL_BINARIES:
            src = TERMUX_PREFIX / rel
            add_file(zf, seen, src, f"usr/{rel}")
            tool_paths.append(src.resolve())

        git_core = TERMUX_PREFIX / "libexec/git-core"
        git_binaries: list[Path] = []
        for name in GIT_CORE_BINARIES:
            src = git_core / name
            add_file(zf, seen, src, f"usr/libexec/git-core/{name}")
            git_binaries.append(src.resolve())
        for name in GIT_CORE_SCRIPTS:
            src = git_core / name
            if not src.is_file():
                raise SystemExit(f"Script git ausente: {src}")
            add_bytes(zf, seen, f"usr/libexec/git-core/{name}", rewrite_script_bytes(src))
        mergetools = git_core / "mergetools"
        if mergetools.is_dir():
            for src in sorted(mergetools.iterdir()):
                if src.is_file() and not src.is_symlink():
                    add_bytes(zf, seen, f"usr/libexec/git-core/mergetools/{src.name}",
                              rewrite_script_bytes(src))
        remote_https = (
            "#!/system/bin/sh\n"
            'case "$0" in */*) DIR="${0%/*}" ;; *) DIR="." ;; esac\n'
            'exec "$DIR/git-remote-http" "$@"\n'
        )
        add_bytes(zf, seen, "usr/libexec/git-core/git-remote-https", remote_https.encode("utf-8"))
        for name, subcommand in (
            ("git-upload-pack", "upload-pack"),
            ("git-receive-pack", "receive-pack"),
            ("git-upload-archive", "upload-archive"),
        ):
            wrapper = (
                "#!/system/bin/sh\n"
                'case "$0" in */*) DIR="${0%/*}" ;; *) DIR="." ;; esac\n'
                f'exec "$DIR/../../bin/git" {subcommand} "$@"\n'
            )
            add_bytes(zf, seen, f"usr/libexec/git-core/{name}", wrapper.encode("utf-8"))
        python_wrapper = (
            "#!/system/bin/sh\n"
            'case "$0" in */*) DIR="${0%/*}" ;; *) DIR="." ;; esac\n'
            'exec "$DIR/python3.14" "$@"\n'
        )
        for name in ("python", "python3"):
            add_bytes(zf, seen, f"usr/bin/{name}", python_wrapper.encode("utf-8"))
        zencode_cli_wrappers = {
            "zencode-mobile": "ZenCode/src/zencode_mobile.py",
            "zencode-daemon": "ZenCode/src/zencode_setup.py",
            "zencode-pkg": "ZenCode/src/zencode_pkg.py",
            "pkg": "ZenCode/src/zencode_pkg.py",
        }
        for name, rel_script in zencode_cli_wrappers.items():
            extra = " --daemon" if name == "zencode-daemon" else ""
            wrapper = (
                "#!/system/bin/sh\n"
                'case "$0" in */*) DIR="${0%/*}" ;; *) DIR="." ;; esac\n'
                'APP="${DIR%/*/*}"\n'
                f'exec "$DIR/python3.14" "$APP/{rel_script}"{extra} "$@"\n'
            )
            add_bytes(zf, seen, f"usr/bin/{name}", wrapper.encode("utf-8"))
        templates = TERMUX_PREFIX / "share/git-core/templates"
        if templates.is_dir():
            for src in sorted(templates.rglob("*")):
                if src.is_file():
                    rel = src.relative_to(templates).as_posix()
                    add_bytes(zf, seen, f"usr/share/git-core/templates/{rel}",
                              rewrite_script_bytes(src))
        for lib in collect_library_deps(tool_paths + git_binaries):
            add_file(zf, seen, lib, f"usr/lib/{lib.name}")

        agents_dir = HOME / ".config/opencode1/opencode/agents"
        if agents_dir.is_dir():
            for agent in sorted(agents_dir.glob("*.md")):
                add_file(zf, seen, agent, f"defaults/agents/{agent.name}")
        zf.writestr("defaults/opencode.json", json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
        seen.add("defaults/opencode.json")


def build_apk() -> Path:
    aapt2 = which_tool("aapt2")
    javac = which_tool("javac")
    d8 = which_tool("d8")
    apksigner = which_tool("apksigner")
    zipalign = which_tool("zipalign")
    keytool = which_tool("keytool")
    android_jar = find_android_jar()

    shutil.rmtree(BUILD, ignore_errors=True)
    (BUILD / "gen").mkdir(parents=True)
    (BUILD / "classes").mkdir(parents=True)
    (BUILD / "dex").mkdir(parents=True)
    (BUILD / "assets").mkdir(parents=True)
    DIST.mkdir(parents=True, exist_ok=True)

    icons_dir = RES / "mipmap-xxxhdpi"
    icons_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PROJECT / "assets/mobile/icon-192.png", icons_dir / "ic_launcher.png")
    shutil.copyfile(PROJECT / "assets/mobile/adaptive-fg.png", icons_dir / "ic_launcher_fg.png")
    shutil.copyfile(PROJECT / "assets/mobile/icon-512.png", icons_dir / "ic_launcher_bg.png")
    drawable_dir = RES / "drawable"
    drawable_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PROJECT / "assets/mobile/ic_stat_zencode.png", drawable_dir / "ic_stat_zencode.png")
    shutil.copyfile(PROJECT / "assets/mobile/icon-192.png", drawable_dir / "ic_launcher_zencode.png")

    runtime_zip = BUILD / "assets/runtime.zip"
    print("Preparando runtime.zip...")
    build_runtime_zip(runtime_zip)
    print(f"runtime.zip: {runtime_zip.stat().st_size / (1024 * 1024):.1f} MiB")

    res_zip = BUILD / "res.zip"
    run([aapt2, "compile", "--dir", RES, "-o", res_zip])
    base_apk = BUILD / "base.apk"
    run(
        [
            aapt2,
            "link",
            "-o",
            base_apk,
            "-I",
            android_jar,
            "--manifest",
            MANIFEST,
            "-A",
            BUILD / "assets",
            "--java",
            BUILD / "gen",
            "--min-sdk-version",
            "26",
            "--target-sdk-version",
            "28",
            "--version-code",
            str(VERSION_CODE),
            "--version-name",
            VERSION_NAME,
            "-0",
            "zip",
            res_zip,
        ]
    )

    java_files = sorted(str(p) for p in (BUILD / "gen").rglob("*.java"))
    java_files += sorted(str(p) for p in SRC_JAVA.rglob("*.java"))
    run(
        [
            javac,
            "-encoding",
            "UTF-8",
            "-source",
            "8",
            "-target",
            "8",
            "-cp",
            android_jar,
            "-d",
            BUILD / "classes",
            *java_files,
        ]
    )
    class_files = sorted(str(p) for p in (BUILD / "classes").rglob("*.class"))
    run([d8, "--lib", android_jar, "--output", BUILD / "dex", *class_files])

    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(BUILD / "dex/classes.dex", "classes.dex")

    aligned = BUILD / "aligned.apk"
    run([zipalign, "-f", "-p", "4", base_apk, aligned])

    keystore = PACKAGING / "debug.keystore"
    if not keystore.is_file():
        run(
            [
                keytool,
                "-genkeypair",
                "-alias",
                "androiddebugkey",
                "-keyalg",
                "RSA",
                "-keysize",
                "2048",
                "-validity",
                "10000",
                "-keystore",
                keystore,
                "-storepass",
                "android",
                "-keypass",
                "android",
                "-dname",
                "CN=Android Debug,O=Android,C=US",
            ]
        )
    OUTPUT.unlink(missing_ok=True)
    run(
        [
            apksigner,
            "sign",
            "--ks",
            keystore,
            "--ks-pass",
            "pass:android",
            "--key-pass",
            "pass:android",
            "--out",
            OUTPUT,
            aligned,
        ]
    )
    run([apksigner, "verify", "--verbose", "--print-certs", OUTPUT])
    return OUTPUT


def main() -> int:
    output = build_apk()
    print(f"APK: {output} ({output.stat().st_size / (1024 * 1024):.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
