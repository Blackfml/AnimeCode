#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.release.metadata import load_release

CHANGELOG_PATH = ROOT / "scripts/release/CHANGELOGS.json"
DEFAULT_REPO = "Blackfml/AnimeCode"
DEFAULT_APK = ROOT / "dist/ZenCode.apk"
API = "https://api.github.com"
UPLOAD_CHUNK = 256 * 1024


def _token() -> str:
    token = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not token:
        raise RuntimeError("Defina GH_TOKEN ou GITHUB_TOKEN com permissão de Releases.")
    return token


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _version_pattern(path: Path, pattern: str) -> str:
    match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise RuntimeError(f"Metadado de versão ausente em {path.relative_to(ROOT)}")
    return match.group(1)


def _validate_versions(version: str) -> None:
    common = _version_pattern(ROOT / "src/zencode_common.py", r'^VERSION = "([^"]+)"$')
    build_name = _version_pattern(
        ROOT / "packaging/android/build_apk.py", r'^VERSION_NAME = "([^"]+)"$'
    )
    build_code = _version_pattern(
        ROOT / "packaging/android/build_apk.py", r"^VERSION_CODE = ([0-9]+)$"
    )
    manifest = (ROOT / "packaging/android/AndroidManifest.xml").read_text(encoding="utf-8")
    manifest_name = re.search(r'android:versionName="([^"]+)"', manifest)
    manifest_code = re.search(r'android:versionCode="([0-9]+)"', manifest)
    values = {
        "src/zencode_common.py": common,
        "packaging/android/build_apk.py VERSION_NAME": build_name,
        "AndroidManifest.xml versionName": manifest_name.group(1) if manifest_name else "",
    }
    wrong = {name: value for name, value in values.items() if value != version}
    if wrong:
        details = ", ".join(f"{name}={value!r}" for name, value in wrong.items())
        raise RuntimeError(f"Versões divergentes para {version}: {details}")
    if not manifest_code or manifest_code.group(1) != build_code:
        raise RuntimeError("versionCode divergente entre AndroidManifest.xml e build_apk.py")
    runtime = (ROOT / "packaging/android/src/com/kore/mobile/RuntimeManager.java").read_text(
        encoding="utf-8"
    )
    if not re.search(r'RUNTIME_VERSION = "[^"]+"', runtime):
        raise RuntimeError("RUNTIME_VERSION ausente em RuntimeManager.java")


def _build_apk(apk: Path) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "packaging/android/build_apk.py")],
        cwd=ROOT,
        check=True,
    )
    if not apk.is_file():
        raise RuntimeError(f"Build não gerou o APK esperado: {apk}")


def _apk_badging(apk: Path, version: str, version_code: str) -> None:
    candidates = [
        shutil.which("aapt2"),
        str(Path(os.environ.get("PREFIX") or sys.prefix) / "bin/aapt2"),
    ]
    tool = next((item for item in candidates if item and Path(item).is_file()), "")
    if not tool:
        return
    result = subprocess.run(
        [tool, "dump", "badging", str(apk)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    )
    match = re.search(
        r"package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']+)'",
        result.stdout,
    )
    if not match:
        raise RuntimeError("Não foi possível ler name/versionCode/versionName do APK.")
    package, code, name = match.groups()
    if package != "com.kore.mobile" or code != version_code or name != version:
        raise RuntimeError(
            f"APK diverge do release: {package} {name} ({code}); esperado com.kore.mobile {version} ({version_code})"
        )


def _api(
    method: str,
    path_or_url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: float = 60.0,
    attempts: int = 3,
) -> tuple[int, Any]:
    url = path_or_url if path_or_url.startswith("http") else API + path_or_url
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ZenCode-publisher",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    last_error = ""
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                return response.status, json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                data = json.loads(raw) if raw.strip() else None
            except ValueError:
                data = None
            if exc.code == 404:
                return 404, data
            message = data.get("message") if isinstance(data, dict) else raw[:300]
            if exc.code >= 500 or exc.code == 429:
                last_error = f"HTTP {exc.code}: {message}"
            else:
                raise RuntimeError(f"GitHub API {method} {url}: HTTP {exc.code}: {message}") from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < attempts:
            time.sleep(min(20, 2 ** attempt))
    raise RuntimeError(f"GitHub API {method} {url} falhou após {attempts} tentativas: {last_error}")


def _find_release(repo: str, tag: str, token: str) -> dict[str, Any] | None:
    status, releases = _api("GET", f"/repos/{repo}/releases?per_page=100", token)
    if status != 200 or not isinstance(releases, list):
        raise RuntimeError("Não foi possível listar as releases do repositório.")
    for release in releases:
        if isinstance(release, dict) and release.get("tag_name") == tag:
            return release
    return None


def _find_asset(release: dict[str, Any], name: str) -> dict[str, Any] | None:
    for asset in release.get("assets") or []:
        if isinstance(asset, dict) and asset.get("name") == name:
            return asset
    return None


def _asset_matches(asset: dict[str, Any], path: Path, sha256: str) -> bool:
    try:
        if int(asset.get("size") or -1) != path.stat().st_size:
            return False
    except (TypeError, ValueError):
        return False
    digest = str(asset.get("digest") or "").strip().lower()
    if digest:
        return digest == f"sha256:{sha256}"
    return True


def _delete_asset(repo: str, asset_id: int, token: str) -> None:
    status, _ = _api("DELETE", f"/repos/{repo}/releases/assets/{asset_id}", token)
    if status not in (200, 204, 404):
        raise RuntimeError(f"Falha ao remover asset antigo {asset_id}: HTTP {status}")


def _upload_once(
    upload_url: str,
    path: Path,
    name: str,
    content_type: str,
    token: str,
    timeout: float,
) -> tuple[int, bytes]:
    parsed = urllib.parse.urlsplit(upload_url.split("{", 1)[0])
    target = parsed.path + "?" + urllib.parse.urlencode({"name": name})
    connection = http.client.HTTPSConnection(parsed.netloc, timeout=timeout)
    try:
        connection.putrequest("POST", target)
        connection.putheader("Authorization", f"Bearer {token}")
        connection.putheader("Accept", "application/vnd.github+json")
        connection.putheader("X-GitHub-Api-Version", "2022-11-28")
        connection.putheader("User-Agent", "ZenCode-publisher")
        connection.putheader("Content-Type", content_type)
        connection.putheader("Content-Length", str(path.stat().st_size))
        connection.endheaders()
        total = path.stat().st_size
        sent = 0
        last_percent = -1
        with path.open("rb") as stream:
            while chunk := stream.read(UPLOAD_CHUNK):
                connection.send(chunk)
                sent += len(chunk)
                percent = 100 if not total else int(sent * 100 / total)
                if percent >= last_percent + 10 or percent == 100:
                    print(f"  {name}: {percent}%", flush=True)
                    last_percent = percent
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def _upload_asset(
    repo: str,
    release: dict[str, Any],
    path: Path,
    name: str,
    content_type: str,
    sha256: str,
    token: str,
    timeout: float,
) -> dict[str, Any]:
    existing = _find_asset(release, name)
    if existing is not None:
        if _asset_matches(existing, path, sha256):
            print(f"Asset já enviado e conferido: {name}")
            return existing
        print(f"Removendo asset divergente: {name}")
        _delete_asset(repo, int(existing.get("id") or 0), token)
    upload_url = str(release.get("upload_url") or "")
    if not upload_url:
        raise RuntimeError("Release sem upload_url.")
    attempts = int(os.environ.get("ZENCODE_UPLOAD_ATTEMPTS") or 5)
    for attempt in range(1, attempts + 1):
        print(f"Enviando {name} ({path.stat().st_size} bytes), tentativa {attempt}/{attempts}…", flush=True)
        try:
            status, raw = _upload_once(upload_url, path, name, content_type, token, timeout)
        except (OSError, http.client.HTTPException, socket.timeout, TimeoutError) as exc:
            error = f"{type(exc).__name__}: {exc}"
        else:
            if status in (200, 201):
                print(f"Asset enviado: {name}")
                return json.loads(raw.decode("utf-8", "replace"))
            text = raw.decode("utf-8", "replace")
            if status == 422 and "already_exists" in text:
                refreshed = _find_release(repo, str(release.get("tag_name") or ""), token)
                if refreshed:
                    stale = _find_asset(refreshed, name)
                    if stale:
                        _delete_asset(repo, int(stale.get("id") or 0), token)
                error = "asset already_exists"
            else:
                error = f"HTTP {status}: {text[:300]}"
        if attempt < attempts:
            wait = min(30, 2 ** attempt)
            print(f"Falha no upload ({error}); retomando em {wait}s…", flush=True)
            time.sleep(wait)
        else:
            raise RuntimeError(f"Upload de {name} falhou após {attempts} tentativas: {error}")
    raise RuntimeError(f"Upload de {name} não concluído.")


def _write_checksum(apk: Path, name: str, sha256: str) -> Path:
    checksum_path = apk.parent / f"{name}.sha256"
    checksum_path.write_text(f"{sha256}  {name}\n", encoding="utf-8", newline="\n")
    return checksum_path


def _ensure_release(
    repo: str,
    tag: str,
    version: str,
    notes: str,
    token: str,
) -> tuple[dict[str, Any], bool]:
    existing = _find_release(repo, tag, token)
    title = f"ZenCode {version}"
    if existing is not None:
        if not existing.get("draft"):
            return existing, False
        if existing.get("name") != title or existing.get("body") != notes:
            status, updated = _api(
                "PATCH",
                f"/repos/{repo}/releases/{existing['id']}",
                token,
                {"name": title, "body": notes},
            )
            if status != 200 or not isinstance(updated, dict):
                raise RuntimeError("Falha ao atualizar o rascunho da release.")
            return updated, True
        return existing, True
    status, created = _api(
        "POST",
        f"/repos/{repo}/releases",
        token,
        {
            "tag_name": tag,
            "name": title,
            "body": notes,
            "draft": True,
            "prerelease": False,
        },
    )
    if status not in (200, 201) or not isinstance(created, dict):
        raise RuntimeError("Falha ao criar o rascunho da release.")
    return created, True


def _published_asset_ok(release: dict[str, Any], apk_name: str, apk: Path, sha256: str) -> bool:
    asset = _find_asset(release, apk_name)
    return asset is not None and _asset_matches(asset, apk, sha256)


def _write_manifest(version: str, url: str, sha256: str, size: int, notes: str, published_at: str) -> None:
    manifest = {
        "url": url,
        "notes": notes,
        "published_at": published_at,
        "version": version,
        "sha256": sha256,
        "size": size,
    }
    (ROOT / "latest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Publica o APK do ZenCode como release do GitHub.")
    parser.add_argument("--repo", default=os.environ.get("ZENCODE_RELEASE_REPO") or DEFAULT_REPO)
    parser.add_argument("--apk", type=Path, default=DEFAULT_APK)
    parser.add_argument("--tag")
    parser.add_argument("--build", action="store_true", help="Compila o APK antes de publicar")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-manifest", action="store_true")
    args = parser.parse_args()

    release = load_release(CHANGELOG_PATH)
    version = release.version
    tag = args.tag or release.tag
    if tag != release.tag:
        raise SystemExit(f"Tag {tag!r} diverge da versão {version!r} em CHANGELOGS.json.")
    _validate_versions(version)
    apk = args.apk if args.apk.is_absolute() else ROOT / args.apk
    if args.build:
        _build_apk(apk)
    if not apk.is_file():
        raise SystemExit(f"APK não encontrado: {apk}. Use --build ou compile primeiro.")
    _apk_badging(apk, version, _version_pattern(ROOT / "packaging/android/build_apk.py", r"^VERSION_CODE = ([0-9]+)$"))
    sha256 = _sha256_file(apk)
    apk_name = f"ZenCode-{version}.apk"
    checksum_name = f"{apk_name}.sha256"
    checksum_path = _write_checksum(apk, apk_name, sha256)
    size = apk.stat().st_size

    print(f"Versão: {version} | Tag: {tag} | Repositório: {args.repo}")
    print(f"APK: {apk} ({size} bytes) -> asset {apk_name}")
    print(f"SHA-256: {sha256}")
    if args.dry_run:
        print(f"Notas: {len(release.markdown)} caracteres")
        print(f"Checksum local: {checksum_path}")
        return 0

    token = _token()
    github_release, is_draft = _ensure_release(args.repo, tag, version, release.markdown, token)
    if not is_draft:
        if _published_asset_ok(github_release, apk_name, apk, sha256):
            print(f"Release já publicada com o APK conferido: {github_release.get('html_url')}")
            if not args.no_manifest:
                url = next(
                    (
                        str(asset.get("browser_download_url") or "")
                        for asset in github_release.get("assets") or []
                        if isinstance(asset, dict) and asset.get("name") == apk_name
                    ),
                    "",
                )
                _write_manifest(
                    version,
                    url,
                    sha256,
                    size,
                    release.markdown,
                    str(github_release.get("published_at") or ""),
                )
            return 0
        raise SystemExit(f"A release {tag} já está publicada com outro conteúdo; incremente a versão.")

    _upload_asset(
        args.repo,
        github_release,
        apk,
        apk_name,
        "application/vnd.android.package-archive",
        sha256,
        token,
        float(os.environ.get("ZENCODE_UPLOAD_TIMEOUT") or 900),
    )
    refreshed = _find_release(args.repo, tag, token)
    if refreshed is None:
        raise RuntimeError("Release desapareceu durante o upload.")
    _upload_asset(
        args.repo,
        refreshed,
        checksum_path,
        checksum_name,
        "text/plain",
        _sha256_file(checksum_path),
        token,
        60.0,
    )
    status, published = _api(
        "PATCH",
        f"/repos/{args.repo}/releases/{refreshed['id']}",
        token,
        {"draft": False, "prerelease": False, "make_latest": "true"},
    )
    if status != 200 or not isinstance(published, dict):
        raise RuntimeError("Falha ao publicar a release.")
    final = _find_release(args.repo, tag, token) or published
    url = next(
        (
            str(asset.get("browser_download_url") or "")
            for asset in final.get("assets") or []
            if isinstance(asset, dict) and asset.get("name") == apk_name
        ),
        f"https://github.com/{args.repo}/releases/download/{tag}/{urllib.parse.quote(apk_name)}",
    )
    published_at = str(final.get("published_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    if not args.no_manifest:
        _write_manifest(version, url, sha256, size, release.markdown, published_at)
    print(f"Release publicada: {final.get('html_url') or published.get('html_url')}")
    print(f"APK: {url}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as error:
        print(f"Erro: {error}", file=sys.stderr)
        raise SystemExit(1)
