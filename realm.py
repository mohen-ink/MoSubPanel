"""Realm 2.x TOML configuration management & systemd service integration."""

from __future__ import annotations

import shutil
import subprocess
import threading
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any


DEFAULT_LOG = {"level": "warn", "output": "stdout"}
DEFAULT_DNS = {
    "mode": "ipv4_only",
    "protocol": "tcp_and_udp",
    "min_ttl": 60,
    "max_ttl": 300,
    "cache_size": 64,
}
DEFAULT_NETWORK = {"no_tcp": False, "use_udp": False}


def _toml_str(val: str) -> str:
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _toml_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, str):
        return _toml_str(val)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_val(x) for x in val) + "]"
    return _toml_str(str(val))


def parse_listen_port(listen: str) -> int | None:
    try:
        return int(listen.rsplit(":", 1)[1])
    except Exception:
        return None


def endpoint_protocol(ep: dict[str, Any], global_net: dict[str, Any]) -> str:
    ep_net = ep.get("network") or {}
    no_tcp = ep_net.get("no_tcp", global_net.get("no_tcp", False))
    use_udp = ep_net.get("use_udp", global_net.get("use_udp", False))
    if not no_tcp and use_udp:
        return "both"
    if no_tcp and use_udp:
        return "udp"
    return "tcp"


def load_realm_config(config_path: str) -> dict[str, Any]:
    p = Path(config_path)
    if not p.exists():
        return {
            "log": dict(DEFAULT_LOG),
            "dns": dict(DEFAULT_DNS),
            "network": dict(DEFAULT_NETWORK),
            "endpoints": [],
        }
    with open(p, "rb") as f:
        data = tomllib.load(f)
    data.setdefault("log", dict(DEFAULT_LOG))
    data.setdefault("dns", dict(DEFAULT_DNS))
    data.setdefault("network", dict(DEFAULT_NETWORK))
    data.setdefault("endpoints", [])
    return data


def render_realm_toml(data: dict[str, Any]) -> str:
    lines: list[str] = []

    for section in ("log", "dns", "network"):
        sec_data = data.get(section)
        if isinstance(sec_data, dict) and sec_data:
            lines.append(f"[{section}]")
            for k, v in sec_data.items():
                lines.append(f"{k} = {_toml_val(v)}")
            lines.append("")

    for ep in data.get("endpoints", []):
        lines.append("[[endpoints]]")
        for k in ("listen", "remote"):
            if k in ep:
                lines.append(f"{k} = {_toml_val(ep[k])}")
        for k, v in ep.items():
            if k in ("listen", "remote", "network"):
                continue
            if not isinstance(v, dict):
                lines.append(f"{k} = {_toml_val(v)}")
        ep_net = ep.get("network")
        if isinstance(ep_net, dict) and ep_net:
            lines.append("[endpoints.network]")
            for nk, nv in ep_net.items():
                lines.append(f"{nk} = {_toml_val(nv)}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_realm_config(config_path: str, data: dict[str, Any]) -> str:
    """Validate rendered TOML, backup existing file, and write atomically."""
    toml_text = render_realm_toml(data)
    # Validate syntax with tomllib before writing
    tomllib.loads(toml_text)

    p = Path(config_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = p.parent / "backups"
        backup_dir.mkdir(exist_ok=True)
        shutil.copy2(p, backup_dir / f"config.toml.bak.{ts}")
        # Keep only the 20 most recent backups
        backups = sorted(backup_dir.glob("config.toml.bak.*"))
        for old in backups[:-20]:
            old.unlink(missing_ok=True)

    tmp = p.with_suffix(".toml.tmp")
    tmp.write_text(toml_text, encoding="utf-8")
    tmp.replace(p)
    return toml_text


def build_endpoint_entry(listen_port: int, remote_host: str, remote_port: int, protocol: str = "tcp") -> dict[str, Any]:
    host_fmt = f"[{remote_host}]" if ":" in remote_host and not remote_host.startswith("[") else remote_host
    ep: dict[str, Any] = {
        "listen": f"0.0.0.0:{int(listen_port)}",
        "remote": f"{host_fmt}:{int(remote_port)}",
    }
    proto = protocol.lower()
    if proto == "udp":
        ep["network"] = {"no_tcp": True, "use_udp": True}
    elif proto == "both":
        ep["network"] = {"no_tcp": False, "use_udp": True}
    # For pure TCP, omit [endpoints.network] since global [network] has no_tcp=false, use_udp=false
    return ep


def sync_managed_endpoints(
    config_path: str,
    managed_relays: list[dict[str, Any]],
    previous_managed_ports: set[int],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Reconcile subscription-managed relay endpoints in /etc/realm/config.toml while
    preserving any standalone custom endpoints.
    Returns (updated_realm_data, firewall_hints).
    """
    data = load_realm_config(config_path)
    new_managed_ports = {int(r["listen_port"]) for r in managed_relays}
    drop_ports = previous_managed_ports | new_managed_ports

    custom_endpoints: list[dict[str, Any]] = []
    for ep in data.get("endpoints", []):
        p = parse_listen_port(str(ep.get("listen", "")))
        if p is not None and p in drop_ports:
            continue
        custom_endpoints.append(ep)

    managed_endpoints: list[dict[str, Any]] = []
    firewall_hints: list[dict[str, Any]] = []
    for r in sorted(managed_relays, key=lambda x: int(x["listen_port"])):
        port = int(r["listen_port"])
        proto = str(r.get("protocol", "tcp")).lower()
        managed_endpoints.append(
            build_endpoint_entry(port, str(r["remote_host"]), int(r["remote_port"]), proto)
        )
        protos = ["TCP", "UDP"] if proto == "both" else [proto.upper()]
        firewall_hints.append(
            {
                "port": port,
                "protocols": protos,
                "name": r.get("name", ""),
                "remote": f"{r['remote_host']}:{r['remote_port']}",
            }
        )

    # Ensure global network defaults are sane
    data["network"] = {"no_tcp": False, "use_udp": False}
    data["endpoints"] = managed_endpoints + custom_endpoints
    save_realm_config(config_path, data)
    return data, firewall_hints


def allocate_next_port(config_path: str, used_ports: set[int], start_port: int = 24431) -> int:
    data = load_realm_config(config_path)
    occupied = set(used_ports)
    for ep in data.get("endpoints", []):
        p = parse_listen_port(str(ep.get("listen", "")))
        if p is not None:
            occupied.add(p)
    port = max(1024, int(start_port))
    while port in occupied and port < 65535:
        port += 1
    return port


_restart_lock = threading.Lock()
_pending_timer: threading.Timer | None = None


def schedule_realm_restart(service_name: str = "realm.service", delay: float = 1.2) -> tuple[bool, str]:
    """
    Restart realm.service asynchronously after a short delay so the HTTP response
    can finish flush/delivery even when the admin accesses the panel through Realm itself.
    """
    global _pending_timer
    with _restart_lock:
        if _pending_timer is not None:
            _pending_timer.cancel()

        def _do_restart():
            restart_realm_service(service_name)

        t = threading.Timer(delay, _do_restart)
        t.daemon = True
        _pending_timer = t
        t.start()
    return True, "scheduled"


def restart_realm_service(service_name: str = "realm.service") -> tuple[bool, str]:
    try:
        res = subprocess.run(
            ["systemctl", "restart", service_name],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode != 0:
            return False, (res.stderr or res.stdout or f"exit {res.returncode}").strip()
        chk = subprocess.run(
            ["systemctl", "is-active", service_name],
            capture_output=True,
            text=True,
            timeout=5,
        )
        status = chk.stdout.strip()
        return status == "active", status
    except FileNotFoundError:
        return False, "systemctl not available (local dev environment)"
    except Exception as e:
        return False, str(e)


def get_realm_status(service_name: str = "realm.service", log_lines: int = 40) -> dict[str, Any]:
    info: dict[str, Any] = {"service": service_name, "active": False, "state": "unknown", "logs": ""}
    try:
        chk = subprocess.run(
            ["systemctl", "is-active", service_name],
            capture_output=True,
            text=True,
            timeout=5,
        )
        state = chk.stdout.strip() or chk.stderr.strip()
        info["state"] = state
        info["active"] = state == "active"

        j = subprocess.run(
            ["journalctl", "-u", service_name, "-n", str(log_lines), "--no-pager", "-o", "short-iso"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        info["logs"] = j.stdout.strip()
    except FileNotFoundError:
        info["state"] = "unavailable"
        info["logs"] = "systemctl/journalctl unavailable"
    except Exception as e:
        info["state"] = "error"
        info["logs"] = str(e)
    return info
