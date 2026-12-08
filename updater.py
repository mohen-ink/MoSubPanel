"""GitHub Releases self-updater for MoSubPanel (zero external dependencies)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_GITHUB_REPO = "mohen-ink/MoSubPanel"
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

# Runtime files/directories that must NEVER be overwritten or removed during an update.
PROTECTED_TOP_LEVEL = frozenset(
    {
        "config.json",
        "config.json.tmp",
        "data",
        "logs",
        ".git",
        ".venv",
        "__pycache__",
        ".DS_Store",
    }
)

_update_lock = threading.Lock()


def get_current_version(base_dir: Path) -> str:
    vf = base_dir / "VERSION"
    if vf.is_file():
        text = vf.read_text(encoding="utf-8").strip()
        if text:
            return text
    return "v0.0.0"


def parse_version(version: str) -> tuple[int, int, int] | None:
    m = VERSION_RE.match(str(version or "").strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_newer_version(latest: str, current: str) -> bool:
    latest_s = str(latest or "").strip()
    current_s = str(current or "").strip()
    if not latest_s:
        return False
    lv = parse_version(latest_s)
    cv = parse_version(current_s)
    if lv is not None and cv is not None:
        return lv > cv
    return latest_s.lstrip("v") != current_s.lstrip("v")


def normalize_repo(repo: str | None) -> str:
    s = str(repo or "").strip()
    if s.startswith("https://github.com/"):
        s = s[len("https://github.com/"):]
    elif s.startswith("http://github.com/"):
        s = s[len("http://github.com/"):]
    s = s.strip("/")
    if s.endswith(".git"):
        s = s[:-4]
    if REPO_RE.match(s):
        return s
    return DEFAULT_GITHUB_REPO


def normalize_proxy(proxy: str | None) -> str:
    s = str(proxy or "").strip()
    if not s:
        return ""
    if not s.startswith(("http://", "https://")):
        s = "https://" + s
    return s.rstrip("/")


def _apply_proxy(url: str, proxy: str) -> str:
    if not proxy:
        return url
    return f"{proxy}/{url}"


def _http_get_bytes(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> bytes:
    req_headers = {
        "User-Agent": "MoSubPanel-Updater",
        **(headers or {}),
    }
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _fetch_release_json(repo: str, proxy: str = "", tag: str | None = None, current_ver: str = "v0.0.0") -> dict[str, Any]:
    if tag:
        api_url = f"https://api.github.com/repos/{repo}/releases/tags/{urllib.parse.quote(tag.strip())}"
    else:
        api_url = f"https://api.github.com/repos/{repo}/releases/latest"

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"MoSubPanel/{current_ver}",
    }

    urls = [api_url]
    if proxy:
        urls.append(_apply_proxy(api_url, proxy))

    last_err: Exception | None = None
    for idx, url in enumerate(urls):
        try:
            raw = _http_get_bytes(url, headers=headers, timeout=15)
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and data.get("tag_name"):
                return data
            last_err = RuntimeError("GitHub Release 响应格式异常")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                last_err = RuntimeError(f"未找到 GitHub Release（仓库 {repo} 尚未发布或标签不存在）")
                if idx == 0 and not proxy:
                    break
            elif e.code == 403:
                last_err = RuntimeError("GitHub API 请求频率受限（403），请稍后再试")
            else:
                last_err = RuntimeError(f"GitHub API 返回错误 HTTP {e.code}")
        except Exception as e:
            last_err = RuntimeError(f"连接 GitHub 失败: {e}")

    raise last_err or RuntimeError("无法获取 GitHub Release 信息")


def _select_release_assets(release: dict[str, Any], repo: str, tag: str) -> dict[str, Any]:
    assets = release.get("assets") or []
    preferred_name = f"MoSubPanel-{tag}.tar.gz"
    archive_asset: dict[str, Any] | None = None
    checksum_asset: dict[str, Any] | None = None

    for a in assets:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", ""))
        if name == preferred_name:
            archive_asset = a
        elif name.endswith(".tar.gz") and archive_asset is None:
            archive_asset = a
        elif name in ("SHA256SUMS", "sha256sums.txt"):
            checksum_asset = a

    if archive_asset and archive_asset.get("browser_download_url"):
        return {
            "asset_name": str(archive_asset.get("name", preferred_name)),
            "asset_size": int(archive_asset.get("size") or 0),
            "download_url": str(archive_asset["browser_download_url"]),
            "checksum_url": str(checksum_asset["browser_download_url"]) if checksum_asset else "",
            "is_release_asset": True,
        }

    # Fallback to GitHub tag source tarball
    fallback_url = f"https://github.com/{repo}/archive/refs/tags/{urllib.parse.quote(tag)}.tar.gz"
    return {
        "asset_name": f"{tag}.tar.gz",
        "asset_size": 0,
        "download_url": fallback_url,
        "checksum_url": "",
        "is_release_asset": False,
    }


def check_github_update(
    base_dir: Path,
    repo: str | None = None,
    proxy: str | None = None,
) -> dict[str, Any]:
    clean_repo = normalize_repo(repo)
    clean_proxy = normalize_proxy(proxy)
    current = get_current_version(base_dir)
    release = _fetch_release_json(clean_repo, proxy=clean_proxy, current_ver=current)
    tag = str(release.get("tag_name", "")).strip()
    asset_info = _select_release_assets(release, clean_repo, tag)

    return {
        "ok": True,
        "repo": clean_repo,
        "current_version": current,
        "latest_version": tag,
        "has_update": is_newer_version(tag, current),
        "release_name": str(release.get("name") or f"MoSubPanel {tag}"),
        "release_url": str(release.get("html_url") or f"https://github.com/{clean_repo}/releases/tag/{tag}"),
        "published_at": str(release.get("published_at") or ""),
        "changelog": str(release.get("body") or "").strip(),
        "asset_name": asset_info["asset_name"],
        "asset_size": asset_info["asset_size"],
        "has_checksum": bool(asset_info["checksum_url"]),
    }


def _parse_sha256sums(text: str, filename: str) -> str | None:
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        if name == filename or Path(name).name == filename:
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                return digest
    return None


def _safe_extract_tar_gz(archive_path: Path, dest_dir: Path) -> Path:
    dest_resolved = dest_dir.resolve()
    with tarfile.open(archive_path, "r:gz") as tf:
        members = tf.getmembers()
        for m in members:
            if m.issym() or m.islnk() or m.isdev() or m.ischr() or m.isblk() or m.isfifo():
                continue
            member_path = (dest_dir / m.name).resolve()
            if not str(member_path).startswith(str(dest_resolved) + os.sep) and member_path != dest_resolved:
                raise RuntimeError(f"压缩包包含非法路径: {m.name}")
            if m.isdir():
                member_path.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                member_path.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(m)
                if src is None:
                    continue
                with src, open(member_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if m.mode & 0o111:
                    try:
                        os.chmod(member_path, 0o755)
                    except OSError:
                        pass

    # Detect single top-level directory (e.g. MoSubPanel-v0.1.0/)
    top_entries = [p for p in dest_dir.iterdir() if p.name != "__MACOSX"]
    if len(top_entries) == 1 and top_entries[0].is_dir():
        return top_entries[0]
    return dest_dir


def _is_protected_rel(rel: Path) -> bool:
    if not rel.parts:
        return True
    first = rel.parts[0]
    if first in PROTECTED_TOP_LEVEL:
        return True
    if ".bak." in first:
        return True
    if any(part == "__pycache__" for part in rel.parts):
        return True
    return False


def _prune_old_backups(backups_root: Path, keep: int = 5) -> None:
    if not backups_root.is_dir():
        return
    dirs = sorted(
        (p for p in backups_root.iterdir() if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in dirs[keep:]:
        shutil.rmtree(old, ignore_errors=True)


def _atomic_copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.upd.tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def apply_github_update(
    base_dir: Path,
    data_dir: Path,
    repo: str | None = None,
    proxy: str | None = None,
    tag: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if not _update_lock.acquire(blocking=False):
        raise RuntimeError("已有更新任务正在执行，请稍候")

    try:
        clean_repo = normalize_repo(repo)
        clean_proxy = normalize_proxy(proxy)
        current = get_current_version(base_dir)
        release = _fetch_release_json(clean_repo, proxy=clean_proxy, tag=tag, current_ver=current)
        target_tag = str(release.get("tag_name", "")).strip()
        if not target_tag:
            raise RuntimeError("Release 缺少有效版本号")

        if not force and not tag and not is_newer_version(target_tag, current):
            return {
                "ok": True,
                "already_latest": True,
                "previous_version": current,
                "target_version": target_tag,
                "updated_files": 0,
                "checksum_verified": False,
                "restarting": False,
                "message": f"当前已是最新版本 {current}",
            }

        asset = _select_release_assets(release, clean_repo, target_tag)
        download_url = _apply_proxy(asset["download_url"], clean_proxy)
        checksum_url = _apply_proxy(asset["checksum_url"], clean_proxy) if asset["checksum_url"] else ""

        with tempfile.TemporaryDirectory(prefix="mosub_update_") as tmp_str:
            tmp_dir = Path(tmp_str)
            archive_path = tmp_dir / asset["asset_name"]

            # Download release archive (retry direct URL if proxy fails)
            try:
                archive_bytes = _http_get_bytes(download_url, timeout=60)
            except Exception as first_err:
                if clean_proxy and download_url != asset["download_url"]:
                    archive_bytes = _http_get_bytes(asset["download_url"], timeout=60)
                else:
                    raise RuntimeError(f"下载更新包失败: {first_err}") from first_err

            archive_path.write_bytes(archive_bytes)

            # Verify SHA-256 if SHA256SUMS asset exists
            checksum_verified = False
            if checksum_url:
                try:
                    sums_bytes = _http_get_bytes(checksum_url, timeout=20)
                except Exception:
                    sums_bytes = _http_get_bytes(asset["checksum_url"], timeout=20)
                expected_sha = _parse_sha256sums(sums_bytes.decode("utf-8", errors="replace"), asset["asset_name"])
                if not expected_sha:
                    raise RuntimeError(f"SHA256SUMS 中未找到 {asset['asset_name']} 的校验记录")
                actual_sha = hashlib.sha256(archive_bytes).hexdigest().lower()
                if actual_sha != expected_sha:
                    raise RuntimeError(f"更新包 SHA-256 校验失败（期望 {expected_sha[:12]}…，实际 {actual_sha[:12]}…）")
                checksum_verified = True

            extract_root = _safe_extract_tar_gz(archive_path, tmp_dir / "extracted")
            if not (extract_root / "server.py").is_file() or not (extract_root / "static" / "index.html").is_file():
                raise RuntimeError("更新包内容不完整（缺少 server.py 或 static/index.html），已中止更新")

            # Collect files to install
            files_to_copy: list[tuple[Path, Path]] = []
            for src_file in sorted(extract_root.rglob("*")):
                if not src_file.is_file():
                    continue
                rel = src_file.relative_to(extract_root)
                if _is_protected_rel(rel):
                    continue
                files_to_copy.append((src_file, rel))

            if not files_to_copy:
                raise RuntimeError("更新包中未找到可更新的程序文件")

            # Create backup of existing files before replacing
            backups_root = data_dir / "backups"
            ts = time.strftime("%Y%m%d_%H%M%S")
            backup_dir = backups_root / f"{current}_{ts}"
            backup_dir.mkdir(parents=True, exist_ok=True)
            created_new: list[Path] = []
            backed_up: list[Path] = []

            try:
                for _, rel in files_to_copy:
                    target = base_dir / rel
                    if target.is_file():
                        b_dst = backup_dir / rel
                        b_dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, b_dst)
                        backed_up.append(rel)

                for src_file, rel in files_to_copy:
                    target = base_dir / rel
                    existed = target.exists()
                    _atomic_copy_file(src_file, target)
                    if not existed:
                        created_new.append(rel)

                # Ensure VERSION matches installed tag
                ver_file = base_dir / "VERSION"
                tmp_ver = base_dir / ".VERSION.upd.tmp"
                tmp_ver.write_text(f"{target_tag}\n", encoding="utf-8")
                os.replace(tmp_ver, ver_file)
            except Exception as apply_err:
                # Roll back partially applied files
                for rel in backed_up:
                    b_src = backup_dir / rel
                    if b_src.is_file():
                        try:
                            _atomic_copy_file(b_src, base_dir / rel)
                        except Exception:
                            pass
                for rel in created_new:
                    try:
                        (base_dir / rel).unlink(missing_ok=True)
                    except Exception:
                        pass
                raise RuntimeError(f"应用更新失败并已自动回滚: {apply_err}") from apply_err

            _prune_old_backups(backups_root, keep=5)

        return {
            "ok": True,
            "already_latest": False,
            "previous_version": current,
            "target_version": target_tag,
            "updated_files": len(files_to_copy),
            "checksum_verified": checksum_verified,
            "backup_dir": str(backup_dir),
            "restarting": True,
            "message": f"已更新至 {target_tag}，面板将在 1 秒内平滑重启",
        }
    finally:
        _update_lock.release()
