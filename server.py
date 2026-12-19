#!/usr/bin/env python3
"""MoSubPanel: Unified Subscription Manager, Realm Relay Controller & Traffic Monitor."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shlex
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    LoginRateLimiter,
    create_session_token,
    hash_password,
    parse_cookies,
    verify_password,
    verify_session_token,
)
from parser import (
    build_standalone_clash,
    collect_nodes,
    default_relay_protocol,
    dump_clash_yaml,
    fetch_upstream,
    merge_upstream_clash,
    parse_uri,
    resolve_node_entry,
)
from realm import (
    allocate_next_port,
    build_endpoint_entry,
    endpoint_protocol,
    get_realm_status,
    load_realm_config,
    parse_listen_port,
    render_realm_toml,
    restart_realm_service,
    save_realm_config,
    schedule_realm_restart,
    sync_managed_endpoints,
)
from storage import ConfigStore, TrafficDB
from updater import (
    GITHUB_REPO,
    apply_github_update,
    check_github_update,
    get_current_version,
    normalize_proxy,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.environ.get("MOSUB_CONFIG", str(BASE_DIR / "config.json")))
DATA_DIR = Path(os.environ.get("MOSUB_DATA_DIR", str(BASE_DIR / "data")))
STATIC_DIR = BASE_DIR / "static"
AGENT_SCRIPT_PATH = BASE_DIR / "agent" / "mo_traffic_agent.py"

config_store = ConfigStore(CONFIG_PATH)
traffic_db = TrafficDB(DATA_DIR / "traffic.db")
rate_limiter = LoginRateLimiter()
_httpd_instance: ThreadingHTTPServer | None = None
_restart_requested = threading.Event()


def _get_latest_agent_version() -> str:
    try:
        text = AGENT_SCRIPT_PATH.read_text(encoding="utf-8")
        m = re.search(r'^AGENT_VERSION\s*=\s*"([^"]+)"', text, re.MULTILINE)
        return m.group(1).strip() if m else ""
    except OSError:
        return ""


def _static_asset_tag(filename: str) -> str:
    p = STATIC_DIR / filename
    try:
        digest = hashlib.sha256(p.read_bytes()).hexdigest()[:8]
    except OSError:
        digest = "0"
    ver = get_current_version(BASE_DIR).lstrip("v")
    return f"{ver}-{digest}"


def _schedule_panel_restart(delay: float = 1.2) -> None:
    def _worker() -> None:
        time.sleep(delay)
        _restart_requested.set()
        if _httpd_instance is not None:
            try:
                _httpd_instance.shutdown()
            except Exception:
                pass

    threading.Thread(target=_worker, name="panel-restart", daemon=True).start()

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}


def _collect_managed_relays(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    relays: list[dict[str, Any]] = []
    for entry in cfg.get("nodes", []):
        if not entry.get("enabled", True):
            continue
        relay = entry.get("relay") or {}
        if not relay.get("enabled") or not relay.get("listen_port"):
            continue
        parsed = resolve_node_entry(entry)
        if not parsed:
            continue
        relays.append(
            {
                "node_id": entry["id"],
                "name": relay.get("name") or f"YD-{entry.get('name', 'node')}",
                "listen_port": int(relay["listen_port"]),
                "remote_host": str(parsed["server"]),
                "remote_port": int(parsed["port"]),
                "protocol": str(relay.get("protocol") or default_relay_protocol(parsed.get("type", "vless"))).lower(),
            }
        )
    return relays


def _used_relay_ports(cfg: dict[str, Any]) -> set[int]:
    ports: set[int] = set()
    for entry in cfg.get("nodes", []):
        relay = entry.get("relay") or {}
        if relay.get("listen_port"):
            ports.add(int(relay["listen_port"]))
    return ports


def _sync_relay_host_ports(cfg: dict[str, Any], dropped_ports: set[int] | None = None) -> None:
    """Keep local relay host's Realm-managed ports in TrafficDB synced while preserving manual custom ports."""
    realm_cfg = load_realm_config(cfg.get("realm_config_path", "/etc/realm/config.toml"))
    global_net = realm_cfg.get("network") or {}
    name_by_port: dict[int, str] = {}
    for entry in cfg.get("nodes", []):
        relay = entry.get("relay") or {}
        if relay.get("enabled") and relay.get("listen_port"):
            name_by_port[int(relay["listen_port"])] = relay.get("name") or f"YD-{entry.get('name', '')}"

    realm_ports: list[dict[str, Any]] = []
    realm_port_nums: set[int] = set()
    for ep in realm_cfg.get("endpoints", []):
        p = parse_listen_port(str(ep.get("listen", "")))
        if p is None:
            continue
        proto = endpoint_protocol(ep, global_net)
        label = name_by_port.get(p) or f"Relay {p} -> {ep.get('remote', '')}"
        realm_ports.append({
            "port": p,
            "proto": proto,
            "label": label,
            "kind": "proxy",
            "source": "realm",
        })
        realm_port_nums.add(p)

    drop_set = set(dropped_ports or set())
    # Update any host with role == 'relay' while preserving non-Realm manual ports
    dash = traffic_db.get_dashboard(days=1)
    for h in dash["hosts"]:
        if h.get("role") != "relay":
            continue
        preserved: list[dict[str, Any]] = []
        for existing in (h.get("ports") or []):
            if not existing.get("port"):
                continue
            ep_port = int(existing["port"])
            ep_src = str(existing.get("source", "")).lower()
            if ep_src == "realm" or ep_port in realm_port_nums or ep_port in drop_set:
                continue
            preserved.append({
                "port": ep_port,
                "proto": str(existing.get("proto", "tcp")).lower(),
                "label": str(existing.get("label", "")).strip(),
                "kind": str(existing.get("kind", "proxy")).lower() if str(existing.get("kind", "proxy")).lower() in ("proxy", "service") else "proxy",
                "source": "manual",
            })
        traffic_db.upsert_host(h["host_id"], ports=realm_ports + preserved)


def _sync_realm_and_reload(cfg: dict[str, Any], prev_ports: set[int]) -> dict[str, Any]:
    managed = _collect_managed_relays(cfg)
    realm_path = cfg.get("realm_config_path", "/etc/realm/config.toml")
    realm_svc = cfg.get("realm_service_name", "realm.service")
    _, hints = sync_managed_endpoints(realm_path, managed, prev_ports)
    ok, msg = schedule_realm_restart(realm_svc, delay=1.2)
    _sync_relay_host_ports(cfg, dropped_ports=prev_ports)
    return {"restarted": ok, "message": "已写入配置，Realm 将在 1 秒内平滑重载", "firewall_hints": hints}


def _resolve_server_ip(server: str, cache: dict[str, str]) -> str:
    s = server.strip().strip("[]")
    if not s:
        return ""
    if s in cache:
        return cache[s]
    try:
        ipaddress.ip_address(s)
        cache[s] = s
        return s
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(s, None, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            ip = infos[0][4][0]
            cache[s] = ip
            return ip
    except Exception:
        pass
    try:
        infos = socket.getaddrinfo(s, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        if infos:
            ip = infos[0][4][0]
            cache[s] = ip
            return ip
    except Exception:
        pass
    cache[s] = s.lower()
    return cache[s]


def _infer_host_meta(ip: str, node_names: list[str], existing_ids: set[str]) -> tuple[str, str]:
    prefixes: list[str] = []
    for raw in node_names:
        cleaned = re.sub(r"[\s_-]*\d+$", "", str(raw or "").strip())
        if cleaned:
            prefixes.append(cleaned)
    prefix = ""
    if prefixes:
        # Most frequent non-empty prefix
        prefix = max(set(prefixes), key=lambda p: (prefixes.count(p), -len(p)))

    slug = re.sub(r"[^a-z0-9]+", "-", prefix.lower()).strip("-") if prefix else ""
    if not slug:
        slug = "node-" + re.sub(r"[^a-z0-9]+", "-", ip.lower()).strip("-")
    slug = slug[:32] or "node"

    host_id = slug
    counter = 2
    while host_id in existing_ids:
        host_id = f"{slug}-{counter}"
        counter += 1
    existing_ids.add(host_id)

    display_name = f"{prefix} ({ip})" if prefix else ip
    return host_id, display_name


def _plan_sync_hosts_from_nodes(
    cfg: dict[str, Any],
    node_entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare subscription direct nodes against monitored hosts and compute create/update plan."""
    entries = cfg.get("nodes", []) if node_entries is None else node_entries
    dns_cache: dict[str, str] = {}
    relay_host = str(cfg.get("relay_host", "")).strip()
    relay_ip = _resolve_server_ip(relay_host, dns_cache) if relay_host else ""

    groups: dict[str, dict[str, Any]] = {}
    for entry in entries:
        parsed = resolve_node_entry(entry)
        if not parsed:
            continue
        raw_server = str(parsed.get("server", "")).strip()
        port = int(parsed.get("port", 0) or 0)
        if not raw_server or port <= 0:
            continue
        ip = _resolve_server_ip(raw_server, dns_cache)
        if not ip or (relay_ip and ip == relay_ip):
            continue
        proto = default_relay_protocol(str(parsed.get("type", "vless")).lower())
        label = str(entry.get("name") or parsed.get("name") or f"{proto.upper()}/{port}").strip()

        g = groups.setdefault(
            ip,
            {"ip": ip, "servers": [], "node_names": [], "ports_map": {}},
        )
        if raw_server not in g["servers"]:
            g["servers"].append(raw_server)
        g["node_names"].append(label)
        g["ports_map"][(proto, port)] = {"port": port, "proto": proto, "label": label}

    dash = traffic_db.get_dashboard(days=1)
    existing_hosts = dash["hosts"]
    existing_ids = {h["host_id"] for h in existing_hosts}
    host_by_ip: dict[str, dict[str, Any]] = {}
    for h in existing_hosts:
        hip = str(h.get("ip", "")).strip()
        if hip:
            host_by_ip[hip] = h
            resolved_hip = _resolve_server_ip(hip, dns_cache)
            if resolved_hip:
                host_by_ip[resolved_hip] = h

    to_create: list[dict[str, Any]] = []
    to_update: list[dict[str, Any]] = []
    up_to_date = 0

    for ip, g in groups.items():
        desired_ports = sorted(g["ports_map"].values(), key=lambda x: (x["port"], x["proto"]))
        matched = host_by_ip.get(ip)
        if matched is None:
            host_id, display_name = _infer_host_meta(ip, g["node_names"], existing_ids)
            to_create.append(
                {
                    "host_id": host_id,
                    "display_name": display_name,
                    "role": "landing",
                    "ip": ip,
                    "original_servers": g["servers"],
                    "monthly_quota_gb": 0,
                    "quota_mode": "tx",
                    "reset_day": 1,
                    "ports": desired_ports,
                }
            )
        else:
            cur_ports = list(matched.get("ports") or [])
            cur_map: dict[tuple[str, int], dict[str, Any]] = {
                (str(p.get("proto", "tcp")).lower(), int(p["port"])): dict(p)
                for p in cur_ports
                if p.get("port")
            }
            added_ports: list[dict[str, Any]] = []
            renamed_ports: list[dict[str, Any]] = []
            for dp in desired_ports:
                key = (dp["proto"], dp["port"])
                if key not in cur_map:
                    cur_map[key] = dict(dp)
                    added_ports.append(dp)
                elif dp["label"] and cur_map[key].get("label") != dp["label"]:
                    renamed_ports.append(
                        {
                            "port": dp["port"],
                            "proto": dp["proto"],
                            "old_label": cur_map[key].get("label", ""),
                            "new_label": dp["label"],
                        }
                    )
                    cur_map[key]["label"] = dp["label"]

            if added_ports or renamed_ports:
                merged = sorted(cur_map.values(), key=lambda x: (int(x["port"]), str(x["proto"])))
                to_update.append(
                    {
                        "host_id": matched["host_id"],
                        "display_name": matched["display_name"],
                        "ip": matched["ip"] or ip,
                        "online": bool(matched.get("online")),
                        "added_ports": added_ports,
                        "renamed_ports": renamed_ports,
                        "merged_ports": merged,
                    }
                )
            else:
                up_to_date += 1

    return {"to_create": to_create, "to_update": to_update, "up_to_date": up_to_date}


def _build_install_cmd(base_url: str, agent_token: str, host_id: str) -> str:
    url = (
        f"{base_url.rstrip('/')}/api/agent/install.sh"
        f"?token={urllib.parse.quote(agent_token)}&host_id={urllib.parse.quote(host_id)}"
    )
    return f"curl -fsSL '{url}' | sudo bash"


def _apply_sync_hosts(
    cfg: dict[str, Any],
    items_create: list[dict[str, Any]],
    items_update: list[dict[str, Any]],
    base_url: str,
) -> dict[str, Any]:
    agent_token = str((cfg.get("auth") or {}).get("agent_token", ""))
    created_out: list[dict[str, Any]] = []
    updated_out: list[dict[str, Any]] = []

    for item in items_create:
        hid = str(item.get("host_id", "")).strip()
        if not hid:
            continue
        ports = [
            {
                "port": int(p["port"]),
                "proto": str(p.get("proto", "tcp")).lower(),
                "label": str(p.get("label", "")).strip(),
            }
            for p in (item.get("ports") or [])
            if p.get("port")
        ]
        host = traffic_db.upsert_host(
            host_id=hid,
            display_name=str(item.get("display_name") or hid).strip(),
            role=str(item.get("role") or "landing"),
            ip=str(item.get("ip") or "").strip(),
            nic=str(item.get("nic") or "").strip(),
            monthly_quota_gb=float(item.get("monthly_quota_gb") or 0),
            quota_mode=str(item.get("quota_mode") or "tx"),
            reset_day=int(item.get("reset_day") or 1),
            ports=ports,
        )
        created_out.append(
            {
                "host_id": host["host_id"],
                "display_name": host["display_name"],
                "ip": host["ip"],
                "ports": host["ports"],
                "install_cmd": _build_install_cmd(base_url, agent_token, host["host_id"]),
            }
        )

    for item in items_update:
        hid = str(item.get("host_id", "")).strip()
        if not hid:
            continue
        ports = [
            {
                "port": int(p["port"]),
                "proto": str(p.get("proto", "tcp")).lower(),
                "label": str(p.get("label", "")).strip(),
            }
            for p in (item.get("merged_ports") or item.get("ports") or [])
            if p.get("port")
        ]
        host = traffic_db.upsert_host(host_id=hid, ports=ports)
        updated_out.append(
            {
                "host_id": host["host_id"],
                "display_name": host["display_name"],
                "ip": host["ip"],
                "added_count": len(item.get("added_ports") or []),
                "renamed_count": len(item.get("renamed_ports") or []),
            }
        )

    return {"created": created_out, "updated": updated_out}


def _enrich_nodes(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for entry in cfg.get("nodes", []):
        parsed = resolve_node_entry(entry)
        item = {
            "id": entry["id"],
            "name": entry.get("name", ""),
            "source_type": entry.get("source_type", "uri"),
            "uri": entry.get("uri", "") if entry.get("source_type") == "uri" else "",
            "path": entry.get("path", "") if entry.get("source_type") == "xray_file" else "",
            "enabled": bool(entry.get("enabled", True)),
            "relay": entry.get("relay")
            or {
                "enabled": False,
                "name": f"YD-{entry.get('name', 'node')}",
                "listen_port": None,
                "protocol": default_relay_protocol(parsed["type"]) if parsed else "tcp",
            },
            "valid": parsed is not None,
            "parsed": None,
        }
        if parsed:
            item["parsed"] = {
                "type": parsed.get("type", ""),
                "server": parsed.get("server", ""),
                "port": parsed.get("port", 0),
                "network": parsed.get("network", "udp" if parsed.get("type") == "hysteria2" else "tcp"),
                "tls": bool(parsed.get("tls", parsed.get("type") in ("hysteria2", "trojan"))),
                "sni": parsed.get("servername") or parsed.get("sni") or "",
                "has_reality": "reality-opts" in parsed,
                "has_encryption": "encryption" in parsed,
                "has_fingerprint": "fingerprint" in parsed,
            }
        out.append(item)
    return out


def _render_install_script(
    base_url: str,
    agent_token: str,
    host_id: str,
    display_name: str,
    nic: str,
    ports: list[dict[str, Any]],
) -> str:
    cfg_json = json.dumps(
        {
            "server": base_url.rstrip("/"),
            "token": agent_token,
            "host_id": host_id,
            "display_name": display_name or host_id,
            "nic": nic,
            "interval": 30,
            "ports": ports,
        },
        ensure_ascii=False,
        indent=2,
    )
    script_url = f"{base_url.rstrip('/')}/api/agent/script.py?token={urllib.parse.quote(agent_token)}"
    return f"""#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root (e.g., curl ... | sudo bash)"
  exit 1
fi

INSTALL_DIR="/opt/mo-traffic-agent"
CFG_DIR="/etc/mo-traffic-agent"
mkdir -p "$INSTALL_DIR" "$CFG_DIR"

echo "[1/3] Downloading mo_traffic_agent.py ..."
curl -fsSL {shlex.quote(script_url)} -o "$INSTALL_DIR/mo_traffic_agent.py"
chmod +x "$INSTALL_DIR/mo_traffic_agent.py"

echo "[2/3] Writing $CFG_DIR/config.json ..."
cat > "$CFG_DIR/config.json" <<'MOAGENTCFG'
{cfg_json}
MOAGENTCFG
chmod 600 "$CFG_DIR/config.json"

echo "[3/3] Installing & starting systemd service mo-traffic-agent.service ..."
cat > /etc/systemd/system/mo-traffic-agent.service <<'MOAGENTSVC'
[Unit]
Description=MoSubPanel Lightweight Traffic Agent
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 /opt/mo-traffic-agent/mo_traffic_agent.py --config /etc/mo-traffic-agent/config.json
Restart=always
RestartSec=5
MemoryMax=64M

[Install]
WantedBy=multi-user.target
MOAGENTSVC

systemctl daemon-reload
systemctl enable --now mo-traffic-agent.service
systemctl restart mo-traffic-agent.service
sleep 1
systemctl status mo-traffic-agent.service --no-pager -n 10 || true
echo "Done! MoTrafficAgent is reporting to {base_url}"
"""


class MoSubHandler(BaseHTTPRequestHandler):
    server_version = "MoSubPanel/2.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stdout.write(f"[{self.log_date_time_string()}] {self._client_ip()} {fmt % args}\n")
        sys.stdout.flush()

    def _client_ip(self) -> str:
        xff = self.headers.get("X-Real-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return xff or self.client_address[0]

    def _is_https(self) -> bool:
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def _base_url(self, cfg: dict[str, Any]) -> str:
        pub = str(cfg.get("public_base_url", "")).strip().rstrip("/")
        if pub:
            return pub
        scheme = "https" if self._is_https() else "http"
        host = self.headers.get("Host") or f"{cfg.get('relay_host', '127.0.0.1')}:{cfg.get('port', 18900)}"
        return f"{scheme}://{host}"

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("Request body too large")
        raw = self.rfile.read(length).decode("utf-8")
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    def _send_bytes(
        self,
        code: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, payload: Any, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Cache-Control": "no-store"}
        if extra_headers:
            headers.update(extra_headers)
        self._send_bytes(code, body, "application/json; charset=utf-8", headers)

    def _is_authed(self, cfg: dict[str, Any]) -> bool:
        cookies = parse_cookies(self.headers.get("Cookie"))
        token = cookies.get(SESSION_COOKIE_NAME, "")
        secret = str((cfg.get("auth") or {}).get("session_secret", ""))
        return verify_session_token(token, secret)

    def _require_auth(self, cfg: dict[str, Any]) -> bool:
        if not self._is_authed(cfg):
            self._send_json(401, {"error": "未登录或会话已过期"})
            return False
        return True

    def _check_agent_token(self, cfg: dict[str, Any], qs: dict[str, list[str]]) -> bool:
        expected = str((cfg.get("auth") or {}).get("agent_token", ""))
        provided = self.headers.get("X-Agent-Token", "").strip() or qs.get("token", [""])[0].strip()
        return bool(expected and provided and hmac.compare_digest(expected, provided))

    # ------------------------- GET -------------------------
    def do_GET(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed_url.query)

        try:
            cfg = config_store.load()
        except Exception as e:
            self._send_json(500, {"error": f"Failed to load config: {e}"})
            return

        # 1. Health check (public)
        if path == "/health":
            nodes = collect_nodes(cfg)
            self._send_json(200, {"status": "ok", "nodes": len(nodes), "version": get_current_version(BASE_DIR)})
            return

        # 2. Subscription endpoints (backward compatible)
        expected_token = cfg.get("token", "")
        if path == "/sub" or path.startswith("/sub/"):
            token_ok = False
            if not expected_token:
                token_ok = True
            elif path == "/sub" and qs.get("token", [""])[0] == expected_token:
                token_ok = True
            elif path == f"/sub/{expected_token}":
                token_ok = True
            if not token_ok:
                self._send_json(403, {"error": "unauthorized"})
                return
            self._handle_subscription(cfg, qs)
            return

        # 3. Static web assets
        if path == "/" or path == "/index.html":
            self._serve_static("index.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            self._serve_static(rel)
            return

        # 4. Agent download & install script (agent_token auth)
        if path == "/api/agent/script.py":
            if not self._check_agent_token(cfg, qs):
                self._send_json(403, {"error": "invalid agent token"})
                return
            if not AGENT_SCRIPT_PATH.exists():
                self._send_json(404, {"error": "agent script missing"})
                return
            self._send_bytes(200, AGENT_SCRIPT_PATH.read_bytes(), "text/x-python; charset=utf-8")
            return

        if path == "/api/agent/install.sh":
            if not self._check_agent_token(cfg, qs):
                self._send_json(403, {"error": "invalid agent token"})
                return
            host_id = qs.get("host_id", [""])[0].strip()
            if not host_id:
                self._send_json(400, {"error": "host_id required"})
                return
            dash = traffic_db.get_dashboard(days=1)
            h = next((x for x in dash["hosts"] if x["host_id"] == host_id), None)
            display_name = qs.get("display_name", [h["display_name"] if h else host_id])[0]
            nic = qs.get("nic", [h["nic"] if h else ""])[0]
            ports = h["ports"] if h else []
            script = _render_install_script(
                self._base_url(cfg),
                cfg["auth"]["agent_token"],
                host_id,
                display_name,
                nic,
                ports,
            )
            self._send_bytes(200, script.encode("utf-8"), "text/x-shellscript; charset=utf-8")
            return

        # 5. Auth status
        if path == "/api/auth/me":
            self._send_json(200, {"authenticated": self._is_authed(cfg)})
            return

        # 6. Authenticated Admin APIs
        if path.startswith("/api/"):
            if not self._require_auth(cfg):
                return
            try:
                if path == "/api/nodes":
                    used = _used_relay_ports(cfg)
                    next_port = allocate_next_port(
                        cfg.get("realm_config_path", "/etc/realm/config.toml"),
                        used,
                        int(cfg.get("relay_port_start", 24431)),
                    )
                    self._send_json(
                        200,
                        {
                            "nodes": _enrich_nodes(cfg),
                            "relay_host": cfg.get("relay_host", ""),
                            "next_relay_port": next_port,
                        },
                    )
                    return

                if path == "/api/sub/preview":
                    nodes = collect_nodes(cfg)
                    clash_data = build_standalone_clash(nodes)
                    yaml_text = dump_clash_yaml(clash_data)
                    base = self._base_url(cfg)
                    tok = cfg.get("token", "")
                    self._send_json(
                        200,
                        {
                            "node_count": len(nodes),
                            "yaml": yaml_text,
                            "sub_url": f"{base}/sub?token={tok}" if tok else f"{base}/sub",
                            "sub_path_url": f"{base}/sub/{tok}" if tok else f"{base}/sub",
                        },
                    )
                    return

                if path == "/api/realm":
                    realm_path = cfg.get("realm_config_path", "/etc/realm/config.toml")
                    realm_svc = cfg.get("realm_service_name", "realm.service")
                    rcfg = load_realm_config(realm_path)
                    global_net = rcfg.get("network") or {}
                    managed_map = {
                        int(r["listen_port"]): r for r in _collect_managed_relays(cfg)
                    }
                    endpoints = []
                    for ep in rcfg.get("endpoints", []):
                        lp = parse_listen_port(str(ep.get("listen", "")))
                        proto = endpoint_protocol(ep, global_net)
                        m = managed_map.get(lp) if lp is not None else None
                        endpoints.append(
                            {
                                "listen": ep.get("listen", ""),
                                "listen_port": lp,
                                "remote": ep.get("remote", ""),
                                "protocol": proto,
                                "managed": m is not None,
                                "node_id": m["node_id"] if m else None,
                                "node_name": m["name"] if m else "",
                            }
                        )
                    self._send_json(
                        200,
                        {
                            "status": get_realm_status(realm_svc),
                            "endpoints": endpoints,
                            "toml": render_realm_toml(rcfg),
                            "relay_host": cfg.get("relay_host", ""),
                        },
                    )
                    return

                if path == "/api/traffic/dashboard":
                    raw_days = str(qs.get("days", ["14"])[0] or "14").strip().lower()
                    days = 0 if raw_days == "all" else int(raw_days)
                    start_day = qs.get("start", [""])[0].strip() or None
                    end_day = qs.get("end", [""])[0].strip() or None
                    self._send_json(
                        200,
                        traffic_db.get_dashboard(
                            days=days,
                            start_day=start_day,
                            end_day=end_day,
                            latest_agent_version=_get_latest_agent_version(),
                        ),
                    )
                    return

                if path == "/api/traffic/sync-nodes/preview":
                    plan = _plan_sync_hosts_from_nodes(cfg)
                    self._send_json(200, plan)
                    return

                if path == "/api/traffic/install-cmd":
                    host_id = qs.get("host_id", [""])[0].strip()
                    if not host_id:
                        self._send_json(400, {"error": "host_id required"})
                        return
                    base = self._base_url(cfg)
                    tok = cfg["auth"]["agent_token"]
                    url = f"{base}/api/agent/install.sh?token={urllib.parse.quote(tok)}&host_id={urllib.parse.quote(host_id)}"
                    cmd = f"curl -fsSL '{url}' | sudo bash"
                    self._send_json(200, {"host_id": host_id, "command": cmd, "install_url": url})
                    return

                if path == "/api/settings":
                    base = self._base_url(cfg)
                    tok = cfg.get("token", "")
                    scope = str(cfg.get("sub_traffic_scope", "landing"))
                    uinfo = traffic_db.get_subscription_userinfo(scope)
                    hosts_opts = [
                        {"host_id": h["host_id"], "display_name": h["display_name"], "role": h["role"]}
                        for h in traffic_db.get_dashboard(days=1)["hosts"]
                    ]
                    self._send_json(
                        200,
                        {
                            "profile_name": cfg.get("profile_name", "MoVPN"),
                            "token": tok,
                            "upstream_url": cfg.get("upstream_url", ""),
                            "prepend_nodes": bool(cfg.get("prepend_nodes", True)),
                            "relay_host": cfg.get("relay_host", ""),
                            "relay_port_start": int(cfg.get("relay_port_start", 24431)),
                            "public_base_url": cfg.get("public_base_url", ""),
                            "sub_traffic_scope": scope,
                            "sub_userinfo": uinfo,
                            "hosts_options": hosts_opts,
                            "realm_config_path": cfg.get("realm_config_path", "/etc/realm/config.toml"),
                            "realm_service_name": cfg.get("realm_service_name", "realm.service"),
                            "agent_token": (cfg.get("auth") or {}).get("agent_token", ""),
                            "sub_url": f"{base}/sub?token={tok}" if tok else f"{base}/sub",
                            "sub_path_url": f"{base}/sub/{tok}" if tok else f"{base}/sub",
                            "version": get_current_version(BASE_DIR),
                            "github_repo": GITHUB_REPO,
                            "github_proxy": normalize_proxy(cfg.get("github_proxy") or ""),
                        },
                    )
                    return

                if path == "/api/system/update/check":
                    proxy = qs.get("proxy", [cfg.get("github_proxy", "")])[0]
                    info = check_github_update(BASE_DIR, proxy=proxy)
                    self._send_json(200, info)
                    return

                self._send_json(404, {"error": "API endpoint not found"})
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        self._send_json(404, {"error": "not found"})

    # ------------------------- POST -------------------------
    def do_POST(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed_url.query)

        try:
            cfg = config_store.load()
            body = self._read_json_body()
        except Exception as e:
            self._send_json(400, {"error": f"Invalid request: {e}"})
            return

        # 1. Agent report endpoint
        if path == "/api/agent/report":
            if not self._check_agent_token(cfg, qs):
                self._send_json(403, {"error": "invalid agent token"})
                return
            try:
                resp = traffic_db.ingest_report(body, remote_ip=self._client_ip())
                self._send_json(200, resp)
            except Exception as e:
                self._send_json(400, {"error": str(e)})
            return

        # 2. Login / Logout
        if path == "/api/auth/login":
            ip = self._client_ip()
            blocked, retry_after = rate_limiter.is_blocked(ip)
            if blocked:
                self._send_json(429, {"error": f"登录失败次数过多，请 {retry_after} 秒后再试"})
                return
            pw = str(body.get("password", ""))
            stored = str((cfg.get("auth") or {}).get("password_hash", ""))
            if not verify_password(pw, stored):
                rate_limiter.record_failure(ip)
                self._send_json(401, {"error": "密码错误"})
                return
            rate_limiter.clear(ip)
            tok = create_session_token(cfg["auth"]["session_secret"])
            secure_attr = "; Secure" if self._is_https() else ""
            cookie = (
                f"{SESSION_COOKIE_NAME}={tok}; Path=/; HttpOnly; SameSite=Lax; "
                f"Max-Age={SESSION_TTL_SECONDS}{secure_attr}"
            )
            self._send_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie})
            return

        if path == "/api/auth/logout":
            cookie = f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
            self._send_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie})
            return

        # 3. Authed POST endpoints
        if not self._require_auth(cfg):
            return

        try:
            if path == "/api/auth/password":
                old_pw = str(body.get("old_password", ""))
                new_pw = str(body.get("new_password", ""))
                if not verify_password(old_pw, cfg["auth"]["password_hash"]):
                    self._send_json(400, {"error": "当前密码不正确"})
                    return
                if len(new_pw) < 6:
                    self._send_json(400, {"error": "新密码长度至少 6 位"})
                    return
                cfg["auth"]["password_hash"] = hash_password(new_pw)
                cfg["auth"]["session_secret"] = secrets.token_hex(32)
                config_store.save(cfg)
                tok = create_session_token(cfg["auth"]["session_secret"])
                secure_attr = "; Secure" if self._is_https() else ""
                cookie = (
                    f"{SESSION_COOKIE_NAME}={tok}; Path=/; HttpOnly; SameSite=Lax; "
                    f"Max-Age={SESSION_TTL_SECONDS}{secure_attr}"
                )
                self._send_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie})
                return

            if path == "/api/nodes":
                added: list[dict[str, Any]] = []
                # Batch URI import or single node
                if "uris" in body and isinstance(body["uris"], str):
                    lines = [ln.strip() for ln in body["uris"].splitlines() if ln.strip()]
                    if not lines:
                        self._send_json(400, {"error": "请至少粘贴一条代理链接"})
                        return
                    for ln in lines:
                        parsed = parse_uri(ln)
                        if not parsed:
                            self._send_json(400, {"error": f"无法解析链接: {ln[:60]}..."})
                            return
                        name = str(parsed["name"])
                        entry = {
                            "id": f"n_{secrets.token_hex(4)}",
                            "name": name,
                            "source_type": "uri",
                            "uri": ln,
                            "enabled": True,
                            "relay": {
                                "enabled": False,
                                "name": f"YD-{name}",
                                "listen_port": None,
                                "protocol": default_relay_protocol(parsed["type"]),
                            },
                        }
                        cfg.setdefault("nodes", []).append(entry)
                        added.append(entry)
                else:
                    src_type = str(body.get("source_type", "uri"))
                    name = str(body.get("name", "")).strip()
                    if src_type == "uri":
                        uri = str(body.get("uri", "")).strip()
                        parsed = parse_uri(uri, name or None)
                        if not parsed:
                            self._send_json(400, {"error": "代理链接格式无法解析，支持 vless/hysteria2/trojan/vmess/ss"})
                            return
                        final_name = name or str(parsed["name"])
                        entry = {
                            "id": f"n_{secrets.token_hex(4)}",
                            "name": final_name,
                            "source_type": "uri",
                            "uri": uri,
                            "enabled": bool(body.get("enabled", True)),
                            "relay": {
                                "enabled": False,
                                "name": f"YD-{final_name}",
                                "listen_port": None,
                                "protocol": default_relay_protocol(parsed["type"]),
                            },
                        }
                    elif src_type == "xray_file":
                        fpath = str(body.get("path", "")).strip()
                        if not fpath or not Path(fpath).exists():
                            self._send_json(400, {"error": f"Xray 配置文件不存在: {fpath}"})
                            return
                        entry = {
                            "id": f"n_{secrets.token_hex(4)}",
                            "name": name or Path(fpath).stem,
                            "source_type": "xray_file",
                            "path": fpath,
                            "enabled": bool(body.get("enabled", True)),
                            "relay": {
                                "enabled": False,
                                "name": f"YD-{name or Path(fpath).stem}",
                                "listen_port": None,
                                "protocol": "tcp",
                            },
                        }
                        if not resolve_node_entry(entry):
                            self._send_json(400, {"error": "无法从该 Xray 文件中解析出有效出站节点"})
                            return
                    else:
                        self._send_json(400, {"error": f"不支持的节点类型: {src_type}"})
                        return
                    cfg.setdefault("nodes", []).append(entry)
                    added.append(entry)

                config_store.save(cfg)
                host_sync = None
                if body.get("sync_hosts"):
                    plan = _plan_sync_hosts_from_nodes(cfg, added)
                    host_sync = _apply_sync_hosts(
                        cfg,
                        plan["to_create"],
                        plan["to_update"],
                        self._base_url(cfg),
                    )
                self._send_json(
                    200,
                    {"ok": True, "added": len(added), "nodes": _enrich_nodes(cfg), "host_sync": host_sync},
                )
                return

            if path == "/api/nodes/reorder":
                ids = body.get("ids")
                if not isinstance(ids, list):
                    self._send_json(400, {"error": "ids list required"})
                    return
                by_id = {n["id"]: n for n in cfg.get("nodes", [])}
                reordered = [by_id[i] for i in ids if i in by_id]
                remaining = [n for n in cfg.get("nodes", []) if n["id"] not in set(ids)]
                cfg["nodes"] = reordered + remaining
                config_store.save(cfg)
                self._send_json(200, {"ok": True, "nodes": _enrich_nodes(cfg)})
                return

            if path.startswith("/api/nodes/") and path.endswith("/relay"):
                node_id = path[len("/api/nodes/"):-len("/relay")].strip("/")
                entry = next((n for n in cfg.get("nodes", []) if n["id"] == node_id), None)
                if not entry:
                    self._send_json(404, {"error": "节点不存在"})
                    return
                parsed = resolve_node_entry(entry)
                if not parsed:
                    self._send_json(400, {"error": "无法解析节点配置，无法开启中转"})
                    return

                prev_ports = _used_relay_ports(cfg)
                relay = entry.setdefault("relay", {})
                want_enabled = bool(body.get("enabled", not relay.get("enabled", False)))

                if want_enabled:
                    req_port = body.get("listen_port")
                    if req_port:
                        listen_port = int(req_port)
                    elif relay.get("listen_port"):
                        listen_port = int(relay["listen_port"])
                    else:
                        listen_port = allocate_next_port(
                            cfg.get("realm_config_path", "/etc/realm/config.toml"),
                            prev_ports,
                            int(cfg.get("relay_port_start", 24431)),
                        )
                    # Check duplicate port among other managed nodes
                    for other in cfg.get("nodes", []):
                        if other["id"] != node_id and (other.get("relay") or {}).get("enabled"):
                            if int(other["relay"].get("listen_port") or 0) == listen_port:
                                self._send_json(400, {"error": f"端口 {listen_port} 已被节点 {other['name']} 占用"})
                                return
                    proto = str(
                        body.get("protocol")
                        or relay.get("protocol")
                        or default_relay_protocol(parsed.get("type", "vless"))
                    ).lower()
                    if proto not in ("tcp", "udp", "both"):
                        proto = "tcp"
                    relay["enabled"] = True
                    relay["listen_port"] = listen_port
                    relay["name"] = str(body.get("name") or relay.get("name") or f"YD-{entry['name']}").strip()
                    relay["protocol"] = proto
                else:
                    relay["enabled"] = False

                config_store.save(cfg)
                realm_res = _sync_realm_and_reload(cfg, prev_ports)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "nodes": _enrich_nodes(cfg),
                        "realm": realm_res,
                        "changed_port": relay.get("listen_port") if relay.get("enabled") else None,
                        "changed_protocol": relay.get("protocol") if relay.get("enabled") else None,
                    },
                )
                return

            if path == "/api/realm/endpoints":
                listen_port = int(body.get("listen_port", 0))
                remote_host = str(body.get("remote_host", "")).strip()
                remote_port = int(body.get("remote_port", 0))
                proto = str(body.get("protocol", "tcp")).lower()
                if not (1 <= listen_port <= 65535 and 1 <= remote_port <= 65535 and remote_host):
                    self._send_json(400, {"error": "请填写合法的监听端口、目标地址与目标端口"})
                    return
                if proto not in ("tcp", "udp", "both"):
                    proto = "tcp"
                realm_path = cfg.get("realm_config_path", "/etc/realm/config.toml")
                rcfg = load_realm_config(realm_path)
                for ep in rcfg.get("endpoints", []):
                    if parse_listen_port(str(ep.get("listen", ""))) == listen_port:
                        self._send_json(400, {"error": f"监听端口 {listen_port} 已存在"})
                        return
                rcfg.setdefault("endpoints", []).append(
                    build_endpoint_entry(listen_port, remote_host, remote_port, proto)
                )
                save_realm_config(realm_path, rcfg)
                ok, _ = schedule_realm_restart(cfg.get("realm_service_name", "realm.service"), delay=1.2)
                _sync_relay_host_ports(cfg)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "restarted": ok,
                        "message": "已写入配置，Realm 将在 1 秒内平滑重载",
                        "firewall_hint": {
                            "port": listen_port,
                            "protocols": ["TCP", "UDP"] if proto == "both" else [proto.upper()],
                        },
                    },
                )
                return

            if path == "/api/realm/restart":
                ok, _ = schedule_realm_restart(cfg.get("realm_service_name", "realm.service"), delay=1.2)
                self._send_json(200, {"ok": ok, "message": "Realm 将在 1 秒内重载"})
                return

            if path == "/api/traffic/sync-nodes/apply":
                items_create = body.get("create") if isinstance(body.get("create"), list) else []
                items_update = body.get("update") if isinstance(body.get("update"), list) else []
                res = _apply_sync_hosts(cfg, items_create, items_update, self._base_url(cfg))
                self._send_json(200, {"ok": True, **res})
                return

            if path == "/api/traffic/hosts":
                host_id = str(body.get("host_id", "")).strip()
                if not host_id:
                    self._send_json(400, {"error": "host_id 不能为空"})
                    return
                ports = body.get("ports")
                if ports is not None:
                    cleaned_ports = []
                    for p in ports:
                        if p.get("port"):
                            kind = str(p.get("kind", "proxy")).lower()
                            if kind not in ("proxy", "service"):
                                kind = "proxy"
                            src = str(p.get("source", "manual")).lower()
                            if src not in ("realm", "manual"):
                                src = "manual"
                            cleaned_ports.append(
                                {
                                    "port": int(p["port"]),
                                    "proto": str(p.get("proto", "tcp")).lower(),
                                    "label": str(p.get("label", "")).strip(),
                                    "kind": kind,
                                    "source": src,
                                }
                            )
                    ports = cleaned_ports
                host = traffic_db.upsert_host(
                    host_id=host_id,
                    display_name=body.get("display_name"),
                    role=body.get("role"),
                    ip=body.get("ip"),
                    nic=body.get("nic"),
                    monthly_quota_gb=body.get("monthly_quota_gb"),
                    quota_mode=body.get("quota_mode"),
                    reset_day=body.get("reset_day"),
                    ports=ports,
                )
                self._send_json(200, {"ok": True, "host": host})
                return

            if path.startswith("/api/traffic/hosts/") and path.endswith("/reset"):
                host_id = urllib.parse.unquote(path[len("/api/traffic/hosts/"):-len("/reset")].strip("/"))
                clear_daily = bool(body.get("clear_daily", False))
                traffic_db.reset_host_counters(host_id, clear_daily=clear_daily)
                self._send_json(200, {"ok": True})
                return

            if path.startswith("/api/traffic/hosts/") and path.endswith("/sync-ports"):
                _sync_relay_host_ports(cfg)
                self._send_json(200, {"ok": True})
                return

            if path == "/api/system/update/apply":
                proxy = body.get("github_proxy") if "github_proxy" in body else cfg.get("github_proxy", "")
                target_tag = str(body.get("tag", "")).strip() or None
                force = bool(body.get("force", False))
                res = apply_github_update(
                    BASE_DIR,
                    DATA_DIR,
                    proxy=proxy,
                    tag=target_tag,
                    force=force,
                )
                if res.get("restarting"):
                    _schedule_panel_restart(delay=1.2)
                self._send_json(200, res)
                return

            self._send_json(404, {"error": "API endpoint not found"})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    # ------------------------- PUT -------------------------
    def do_PUT(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip("/") or "/"

        try:
            cfg = config_store.load()
            body = self._read_json_body()
        except Exception as e:
            self._send_json(400, {"error": f"Invalid request: {e}"})
            return

        if not self._require_auth(cfg):
            return

        try:
            if path.startswith("/api/nodes/"):
                node_id = path[len("/api/nodes/"):].strip("/")
                entry = next((n for n in cfg.get("nodes", []) if n["id"] == node_id), None)
                if not entry:
                    self._send_json(404, {"error": "节点不存在"})
                    return
                prev_ports = _used_relay_ports(cfg)
                had_relay = bool((entry.get("relay") or {}).get("enabled"))

                if "name" in body and str(body["name"]).strip():
                    entry["name"] = str(body["name"]).strip()
                if "enabled" in body:
                    entry["enabled"] = bool(body["enabled"])
                if entry.get("source_type") == "uri" and "uri" in body:
                    new_uri = str(body["uri"]).strip()
                    if not parse_uri(new_uri, entry["name"]):
                        self._send_json(400, {"error": "修改后的代理链接无法解析"})
                        return
                    entry["uri"] = new_uri
                if entry.get("source_type") == "xray_file" and "path" in body:
                    new_path = str(body["path"]).strip()
                    if not Path(new_path).exists():
                        self._send_json(400, {"error": f"文件不存在: {new_path}"})
                        return
                    entry["path"] = new_path

                config_store.save(cfg)
                realm_res = None
                if had_relay:
                    realm_res = _sync_realm_and_reload(cfg, prev_ports)
                # Keep matching existing landing host port/label in sync on node edit
                edit_plan = _plan_sync_hosts_from_nodes(cfg, [entry])
                if edit_plan["to_update"]:
                    _apply_sync_hosts(cfg, [], edit_plan["to_update"], self._base_url(cfg))
                self._send_json(200, {"ok": True, "nodes": _enrich_nodes(cfg), "realm": realm_res})
                return

            if path == "/api/settings":
                if "profile_name" in body:
                    cfg["profile_name"] = str(body["profile_name"]).strip() or "MoVPN"
                if "upstream_url" in body:
                    cfg["upstream_url"] = str(body["upstream_url"]).strip()
                if "prepend_nodes" in body:
                    cfg["prepend_nodes"] = bool(body["prepend_nodes"])
                if "relay_host" in body:
                    cfg["relay_host"] = str(body["relay_host"]).strip()
                if "relay_port_start" in body:
                    cfg["relay_port_start"] = max(1024, int(body["relay_port_start"]))
                if "public_base_url" in body:
                    cfg["public_base_url"] = str(body["public_base_url"]).strip().rstrip("/")
                if "sub_traffic_scope" in body:
                    cfg["sub_traffic_scope"] = str(body["sub_traffic_scope"]).strip() or "landing"
                if "github_proxy" in body:
                    cfg["github_proxy"] = normalize_proxy(body["github_proxy"])
                if body.get("regenerate_token"):
                    cfg["token"] = secrets.token_hex(12)
                elif "token" in body:
                    cfg["token"] = str(body["token"]).strip()
                if body.get("regenerate_agent_token"):
                    cfg["auth"]["agent_token"] = secrets.token_hex(24)

                config_store.save(cfg)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "token": cfg.get("token", ""),
                        "agent_token": cfg["auth"]["agent_token"],
                    },
                )
                return

            self._send_json(404, {"error": "API endpoint not found"})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    # ------------------------- DELETE -------------------------
    def do_DELETE(self) -> None:
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip("/") or "/"

        try:
            cfg = config_store.load()
        except Exception as e:
            self._send_json(500, {"error": str(e)})
            return

        if not self._require_auth(cfg):
            return

        try:
            if path.startswith("/api/nodes/"):
                node_id = path[len("/api/nodes/"):].strip("/")
                nodes = cfg.get("nodes", [])
                target = next((n for n in nodes if n["id"] == node_id), None)
                if not target:
                    self._send_json(404, {"error": "节点不存在"})
                    return
                prev_ports = _used_relay_ports(cfg)
                had_relay = bool((target.get("relay") or {}).get("enabled"))
                cfg["nodes"] = [n for n in nodes if n["id"] != node_id]
                config_store.save(cfg)
                realm_res = _sync_realm_and_reload(cfg, prev_ports) if had_relay else None
                self._send_json(200, {"ok": True, "nodes": _enrich_nodes(cfg), "realm": realm_res})
                return

            if path.startswith("/api/realm/endpoints/"):
                port_str = path[len("/api/realm/endpoints/"):].strip("/")
                port = int(port_str)
                # Prevent deleting subscription-managed relay directly from custom list
                for r in _collect_managed_relays(cfg):
                    if int(r["listen_port"]) == port:
                        self._send_json(400, {"error": "该端口由订阅节点中转托管，请在「节点管理」中关闭对应中转"})
                        return
                realm_path = cfg.get("realm_config_path", "/etc/realm/config.toml")
                rcfg = load_realm_config(realm_path)
                before = len(rcfg.get("endpoints", []))
                rcfg["endpoints"] = [
                    ep for ep in rcfg.get("endpoints", []) if parse_listen_port(str(ep.get("listen", ""))) != port
                ]
                if len(rcfg["endpoints"]) == before:
                    self._send_json(404, {"error": f"未找到端口 {port} 的转发规则"})
                    return
                save_realm_config(realm_path, rcfg)
                ok, _ = schedule_realm_restart(cfg.get("realm_service_name", "realm.service"), delay=1.2)
                _sync_relay_host_ports(cfg, dropped_ports={port})
                self._send_json(200, {"ok": True, "restarted": ok, "message": "已删除，Realm 将在 1 秒内平滑重载"})
                return

            if path.startswith("/api/traffic/hosts/") and "/ports/" in path:
                rest = path[len("/api/traffic/hosts/"):]
                host_part, mk_part = rest.split("/ports/", 1)
                host_id = urllib.parse.unquote(host_part.strip("/"))
                metric_key = urllib.parse.unquote(mk_part.strip("/"))
                traffic_db.delete_port_counter(host_id, metric_key)
                self._send_json(200, {"ok": True})
                return

            if path.startswith("/api/traffic/hosts/"):
                host_id = urllib.parse.unquote(path[len("/api/traffic/hosts/"):].strip("/"))
                traffic_db.delete_host(host_id)
                self._send_json(200, {"ok": True})
                return

            self._send_json(404, {"error": "API endpoint not found"})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    # ------------------------- Helpers -------------------------
    def _serve_static(self, rel_path: str) -> None:
        clean = Path(rel_path).name
        target = (STATIC_DIR / clean).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(404, {"error": "file not found"})
            return
        mime = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        if clean == "index.html":
            html = target.read_text(encoding="utf-8")
            html = html.replace('href="/static/app.css"', f'href="/static/app.css?v={_static_asset_tag("app.css")}"')
            html = html.replace('src="/static/app.js"', f'src="/static/app.js?v={_static_asset_tag("app.js")}"')
            self._send_bytes(200, html.encode("utf-8"), mime, {"Cache-Control": "no-store, no-cache, must-revalidate"})
            return
        cache = "no-cache, must-revalidate" if target.suffix.lower() in (".html", ".js", ".css") else "public, max-age=86400"
        self._send_bytes(200, target.read_bytes(), mime, {"Cache-Control": cache})

    def _handle_subscription(self, cfg: dict[str, Any], qs: dict[str, list[str]]) -> None:
        try:
            nodes = collect_nodes(cfg)
            if not nodes:
                self._send_json(500, {"error": "No valid outbound nodes found"})
                return

            upstream_url = qs.get("upstream", [cfg.get("upstream_url", "")])[0].strip()
            prepend_param = qs.get("prepend", [None])[0]
            prepend = (
                cfg.get("prepend_nodes", True)
                if prepend_param is None
                else prepend_param.lower() in ("1", "true", "yes")
            )
            groups_param = qs.get("groups", [None])[0]
            target_groups = (
                [g.strip() for g in groups_param.split(",") if g.strip()] if groups_param else None
            )

            extra_headers: dict[str, str] = {}
            if upstream_url:
                upstream_data, up_headers = fetch_upstream(upstream_url)
                clash_data = merge_upstream_clash(
                    upstream_data,
                    nodes,
                    prepend=prepend,
                    target_groups=target_groups,
                )
                if "subscription-userinfo" in up_headers:
                    extra_headers["subscription-userinfo"] = up_headers["subscription-userinfo"]
            else:
                clash_data = build_standalone_clash(nodes)

            if "subscription-userinfo" not in extra_headers:
                uinfo = traffic_db.get_subscription_userinfo(cfg.get("sub_traffic_scope", "landing"))
                if uinfo and uinfo.get("header"):
                    extra_headers["subscription-userinfo"] = uinfo["header"]

            base_url = self._base_url(cfg)
            if base_url:
                extra_headers["profile-web-page-url"] = base_url

            yaml_text = dump_clash_yaml(clash_data)
            body = yaml_text.encode("utf-8")

            profile_name = cfg.get("profile_name", "MoVPN")
            safe_ascii = "".join(c for c in profile_name if c.isascii() and c not in '"\\;') or "MoVPN"
            headers = {
                "Content-Disposition": f"attachment; filename={safe_ascii}",
                "profile-update-interval": "24",
                **extra_headers,
            }
            self._send_bytes(200, body, "text/yaml; charset=utf-8", headers)
        except Exception as e:
            self._send_json(500, {"error": str(e)})


def main() -> None:
    global _httpd_instance
    default_pw = os.environ.get("MOSUB_INIT_PASSWORD") or None
    cfg, gen_pw = config_store.ensure_migrated(default_password=default_pw)
    if gen_pw:
        print(f"[INIT] Generated admin password: {gen_pw}", flush=True)
    host = cfg.get("host", "0.0.0.0")
    port = int(cfg.get("port", 18900))
    httpd = ThreadingHTTPServer((host, port), MoSubHandler)
    _httpd_instance = httpd
    print(f"MoSubPanel {get_current_version(BASE_DIR)} listening on {host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
    if _restart_requested.is_set():
        print("[UPDATE] Restarting MoSubPanel process...", flush=True)
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, [sys.executable, *sys.argv])


if __name__ == "__main__":
    main()
