"""Proxy URI / Xray config parser and Clash Meta (Mihomo) YAML generator."""

from __future__ import annotations

import base64
import copy
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import yaml


class QuotedStr(str):
    pass


class ClashDumper(yaml.SafeDumper):
    pass


def _quoted_str_representer(dumper, data):
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style='"')


ClashDumper.add_representer(QuotedStr, _quoted_str_representer)


def _b64decode_padded(text: str) -> bytes:
    text = text.strip().replace("-", "+").replace("_", "/")
    pad = "=" * (-len(text) % 4)
    return base64.b64decode(text + pad)


def parse_xray_file(path: str, custom_name: str | None = None) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        return []
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    nodes: list[dict[str, Any]] = []
    outbounds = data.get("outbounds", [])
    for idx, ob in enumerate(outbounds):
        proto = ob.get("protocol")
        if proto not in ("vless", "vmess", "trojan"):
            continue

        settings = ob.get("settings", {})
        stream = ob.get("streamSettings", {})
        network = stream.get("network", "tcp")
        security = stream.get("security", "none")

        if proto == "vless":
            vnext = settings.get("vnext", [])
            if not vnext:
                continue
            target = vnext[0]
            users = target.get("users", [])
            if not users:
                continue
            user = users[0]

            server = target.get("address", "")
            port = int(target.get("port", 443))
            n_idx = len(nodes)
            name = (
                custom_name
                if (custom_name and n_idx == 0)
                else (f"{custom_name or server}-{n_idx + 1}" if n_idx > 0 else f"{server}:{port}")
            )

            node: dict[str, Any] = {
                "name": name,
                "type": "vless",
                "server": server,
                "port": port,
                "uuid": QuotedStr(user.get("id", "")),
                "network": network,
                "tls": security in ("tls", "reality"),
                "udp": True,
            }

            if user.get("flow"):
                node["flow"] = user["flow"]
            enc = user.get("encryption", "")
            if enc and enc != "none":
                node["encryption"] = QuotedStr(str(enc))

            if security == "reality":
                rs = stream.get("realitySettings", {})
                if rs.get("serverName"):
                    node["servername"] = rs["serverName"]
                node["client-fingerprint"] = rs.get("fingerprint", "chrome")
                reality_opts: dict[str, Any] = {}
                if rs.get("publicKey"):
                    reality_opts["public-key"] = QuotedStr(str(rs["publicKey"]))
                if rs.get("shortId") is not None and rs.get("shortId") != "":
                    reality_opts["short-id"] = QuotedStr(str(rs["shortId"]))
                reality_opts["support-x25519mlkem768"] = True
                if reality_opts:
                    node["reality-opts"] = reality_opts
            elif security == "tls":
                ts = stream.get("tlsSettings", {})
                if ts.get("serverName"):
                    node["servername"] = ts["serverName"]
                if ts.get("fingerprint"):
                    node["client-fingerprint"] = ts["fingerprint"]
                if ts.get("allowInsecure"):
                    node["skip-cert-verify"] = True

            if network == "ws":
                ws = stream.get("wsSettings", {})
                ws_opts: dict[str, Any] = {}
                if ws.get("path"):
                    ws_opts["path"] = ws["path"]
                if ws.get("headers"):
                    ws_opts["headers"] = ws["headers"]
                if ws_opts:
                    node["ws-opts"] = ws_opts
            elif network == "grpc":
                grpc = stream.get("grpcSettings", {})
                if grpc.get("serviceName"):
                    node["grpc-opts"] = {"grpc-service-name": grpc["serviceName"]}

            nodes.append(node)

        elif proto == "trojan":
            servers = settings.get("servers", [])
            if not servers:
                continue
            target = servers[0]
            server = target.get("address", "")
            port = int(target.get("port", 443))
            name = custom_name if (custom_name and idx == 0) else f"{server}:{port}"
            node = {
                "name": name,
                "type": "trojan",
                "server": server,
                "port": port,
                "password": QuotedStr(target.get("password", "")),
                "udp": True,
            }
            ts = stream.get("tlsSettings", {})
            if ts.get("serverName"):
                node["sni"] = ts["serverName"]
            if ts.get("allowInsecure"):
                node["skip-cert-verify"] = True
            nodes.append(node)

    return nodes


def parse_uri(uri: str, custom_name: str | None = None) -> dict[str, Any] | None:
    uri = uri.strip()
    if not uri:
        return None

    # VMess base64 JSON format
    if uri.lower().startswith("vmess://"):
        raw_b64 = uri[8:].split("#", 1)[0].strip()
        try:
            obj = json.loads(_b64decode_padded(raw_b64).decode("utf-8"))
        except Exception:
            return None
        server = str(obj.get("add", "")).strip()
        port = int(obj.get("port", 443))
        if not server:
            return None
        name = custom_name or str(obj.get("ps") or f"{server}:{port}")
        net = str(obj.get("net") or "tcp")
        tls_enabled = str(obj.get("tls", "")).lower() in ("tls", "1", "true")
        node: dict[str, Any] = {
            "name": name,
            "type": "vmess",
            "server": server,
            "port": port,
            "uuid": QuotedStr(str(obj.get("id", ""))),
            "alterId": int(obj.get("aid", 0)),
            "cipher": str(obj.get("scy") or "auto"),
            "network": net,
            "tls": tls_enabled,
            "udp": True,
        }
        if obj.get("sni"):
            node["servername"] = str(obj["sni"])
        elif tls_enabled and obj.get("host"):
            node["servername"] = str(obj["host"])
        if net == "ws":
            ws_opts: dict[str, Any] = {}
            if obj.get("path"):
                ws_opts["path"] = str(obj["path"])
            if obj.get("host"):
                ws_opts["headers"] = {"Host": str(obj["host"])}
            if ws_opts:
                node["ws-opts"] = ws_opts
        elif net == "grpc" and obj.get("path"):
            node["grpc-opts"] = {"grpc-service-name": str(obj["path"])}
        return node

    parsed = urllib.parse.urlsplit(uri)
    scheme = parsed.scheme.lower()
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

    def qget(key: str, default: str = "") -> str:
        vals = qs.get(key)
        return vals[0] if vals else default

    if scheme == "ss":
        frag_name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else ""
        # SIP002 or legacy base64
        if parsed.hostname and parsed.port:
            server = parsed.hostname
            port = int(parsed.port)
            userinfo = urllib.parse.unquote(parsed.username or "")
            if parsed.password is not None:
                cipher = userinfo
                password = urllib.parse.unquote(parsed.password)
            else:
                decoded = _b64decode_padded(userinfo).decode("utf-8")
                cipher, password = decoded.split(":", 1)
        else:
            raw_part = uri[5:].split("#", 1)[0]
            decoded = _b64decode_padded(raw_part).decode("utf-8")
            cred, hostport = decoded.rsplit("@", 1)
            cipher, password = cred.split(":", 1)
            server, port_s = hostport.rsplit(":", 1)
            port = int(port_s)
        name = custom_name or frag_name or f"{server}:{port}"
        return {
            "name": name,
            "type": "ss",
            "server": server,
            "port": port,
            "cipher": cipher,
            "password": QuotedStr(password),
            "udp": True,
        }

    if scheme == "vless":
        sr_method = ""
        if "@" not in parsed.netloc:
            if not parsed.netloc:
                return None
            try:
                decoded = _b64decode_padded(parsed.netloc).decode("utf-8").strip()
            except Exception:
                return None
            if "@" not in decoded:
                return None
            sub = urllib.parse.urlsplit(f"vless://{decoded}")
            server = sub.hostname or ""
            try:
                port = sub.port or 443
            except ValueError:
                return None
            if sub.password is not None:
                sr_method = urllib.parse.unquote(sub.username or "")
                uuid = urllib.parse.unquote(sub.password)
            else:
                uuid = urllib.parse.unquote(sub.username or "")
        else:
            server = parsed.hostname or ""
            try:
                port = parsed.port or 443
            except ValueError:
                return None
            uuid = urllib.parse.unquote(parsed.username or "")

        if not server or not uuid:
            return None

        raw_name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else qget("remarks")
        name = custom_name or raw_name or f"{server}:{port}"

        raw_net = (qget("type") or qget("obfs") or "tcp").strip().lower()
        network = {"": "tcp", "none": "tcp", "websocket": "ws"}.get(raw_net, raw_net)

        security = qget("security").strip().lower()
        if not security:
            if qget("pbk"):
                security = "reality"
            elif qget("tls").strip().lower() in ("1", "true", "yes"):
                security = "tls"
            else:
                security = "none"

        udp_raw = qget("udp").strip().lower()
        udp_enabled = udp_raw not in ("0", "false", "no") if udp_raw else True

        node = {
            "name": name,
            "type": "vless",
            "server": server,
            "port": int(port),
            "uuid": QuotedStr(uuid),
            "network": network,
            "tls": security in ("tls", "reality"),
            "udp": udp_enabled,
        }

        flow = qget("flow").strip()
        if not flow:
            xtls = qget("xtls").strip().lower()
            if xtls == "2":
                flow = "xtls-rprx-vision"
            elif xtls == "1":
                flow = "xtls-rprx-direct"
            elif xtls and xtls not in ("0", "false", "no", "none"):
                flow = xtls
        if flow:
            node["flow"] = flow

        encryption = qget("encryption").strip()
        if not encryption and sr_method and sr_method.lower() not in ("none", "auto"):
            encryption = sr_method
        if encryption and encryption.lower() not in ("none", "auto"):
            node["encryption"] = QuotedStr(encryption)

        sni = qget("sni") or qget("peer")
        fp = qget("fp") or qget("fingerprint")

        if security == "reality":
            if sni:
                node["servername"] = sni
            node["client-fingerprint"] = fp or "chrome"
            reality_opts: dict[str, Any] = {}
            pbk = qget("pbk")
            if pbk:
                reality_opts["public-key"] = QuotedStr(pbk)
            sid = qget("sid")
            if sid != "":
                reality_opts["short-id"] = QuotedStr(sid)
            reality_opts["support-x25519mlkem768"] = True
            node["reality-opts"] = reality_opts
        elif security == "tls":
            if sni:
                node["servername"] = sni
            if fp:
                node["client-fingerprint"] = fp
            alpn = qget("alpn")
            if alpn:
                node["alpn"] = [x.strip() for x in alpn.split(",") if x.strip()]
            if (qget("allowInsecure") or qget("insecure")).strip().lower() in ("1", "true", "yes"):
                node["skip-cert-verify"] = True

        if network == "ws":
            ws_opts = {}
            ws_path = qget("path")
            if ws_path:
                ws_opts["path"] = ws_path
            ws_host = qget("host")
            ws_headers: dict[str, str] = {}
            if not ws_host:
                obfs_param = qget("obfsParam").strip()
                if obfs_param.startswith("{"):
                    try:
                        parsed_headers = json.loads(obfs_param)
                        if isinstance(parsed_headers, dict):
                            ws_headers = {str(k): str(v) for k, v in parsed_headers.items() if v is not None}
                    except Exception:
                        ws_host = obfs_param
                elif obfs_param:
                    ws_host = obfs_param
            if ws_host:
                ws_headers["Host"] = ws_host
            if ws_headers:
                ws_opts["headers"] = ws_headers
            if ws_opts:
                node["ws-opts"] = ws_opts
        elif network == "grpc":
            svc = qget("serviceName") or qget("path")
            if svc:
                node["grpc-opts"] = {"grpc-service-name": svc}

        return node

    server = parsed.hostname or ""
    if not server:
        return None
    try:
        port = parsed.port or 443
    except ValueError:
        return None
    raw_name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else qget("remarks")
    name = custom_name or raw_name or f"{server}:{port}"

    if scheme in ("hysteria2", "hy2"):
        if parsed.username is not None and parsed.password is not None:
            password = f"{urllib.parse.unquote(parsed.username)}:{urllib.parse.unquote(parsed.password)}"
        else:
            password = urllib.parse.unquote(parsed.username or "")

        node = {
            "name": name,
            "type": "hysteria2",
            "server": server,
            "port": int(port),
            "password": QuotedStr(password),
        }

        mport = qget("mport")
        if mport:
            node["ports"] = QuotedStr(mport)

        obfs = qget("obfs")
        if obfs and obfs != "none":
            node["obfs"] = obfs
            obfs_pw = qget("obfs-password")
            if obfs_pw:
                node["obfs-password"] = QuotedStr(obfs_pw)

        sni = qget("sni")
        if sni:
            node["sni"] = sni

        alpn = qget("alpn")
        if alpn:
            node["alpn"] = [x.strip() for x in alpn.split(",") if x.strip()]

        pin = qget("pinSHA256") or qget("pinsha256")
        if pin:
            clean_pin = pin.replace(":", "").strip().lower()
            node["fingerprint"] = QuotedStr(clean_pin)

        insecure = qget("insecure").lower() in ("1", "true", "yes")
        if insecure:
            node["skip-cert-verify"] = True
        elif pin:
            node["skip-cert-verify"] = False

        return node

    if scheme == "trojan":
        password = urllib.parse.unquote(parsed.username or "")
        node = {
            "name": name,
            "type": "trojan",
            "server": server,
            "port": int(port),
            "password": QuotedStr(password),
            "udp": True,
        }
        sni = qget("sni") or qget("peer")
        if sni:
            node["sni"] = sni
        fp = qget("fp")
        if fp:
            node["client-fingerprint"] = fp
        alpn = qget("alpn")
        if alpn:
            node["alpn"] = [x.strip() for x in alpn.split(",") if x.strip()]
        if qget("allowInsecure").lower() in ("1", "true", "yes"):
            node["skip-cert-verify"] = True
        net = qget("type", "tcp")
        if net == "ws":
            node["network"] = "ws"
            ws_opts = {}
            if qget("path"):
                ws_opts["path"] = qget("path")
            if qget("host"):
                ws_opts["headers"] = {"Host": qget("host")}
            if ws_opts:
                node["ws-opts"] = ws_opts
        elif net == "grpc":
            node["network"] = "grpc"
            if qget("serviceName"):
                node["grpc-opts"] = {"grpc-service-name": qget("serviceName")}
        return node

    return None


def default_relay_protocol(proxy_type: str) -> str:
    if proxy_type in ("hysteria2", "hy2", "tuic", "wireguard"):
        return "udp"
    return "tcp"


def resolve_node_entry(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Resolve a single config node entry into a Clash proxy dict."""
    src_type = entry.get("source_type", "uri")
    name = entry.get("name") or None
    if src_type == "xray_file":
        parsed = parse_xray_file(entry.get("path", ""), name)
        return parsed[0] if parsed else None
    elif src_type == "uri":
        return parse_uri(entry.get("uri", ""), name)
    return None


def collect_nodes(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect all enabled Clash nodes (direct + relay) from unified config (or legacy config)."""
    all_nodes: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    def _add(n: dict[str, Any], override_server=None, override_port=None, override_name=None):
        node = copy.deepcopy(n)
        if override_name:
            node["name"] = str(override_name)
        if override_server:
            node["server"] = str(override_server)
        if override_port is not None:
            node["port"] = int(override_port)
        # Re-wrap QuotedStr after deepcopy if needed
        for k in ("uuid", "password", "encryption", "fingerprint", "obfs-password", "ports"):
            if k in node and isinstance(node[k], str) and not isinstance(node[k], QuotedStr):
                node[k] = QuotedStr(node[k])
        if "reality-opts" in node and isinstance(node["reality-opts"], dict):
            for rk in ("public-key", "short-id"):
                if rk in node["reality-opts"] and isinstance(node["reality-opts"][rk], str):
                    node["reality-opts"][rk] = QuotedStr(node["reality-opts"][rk])

        raw_name = str(node["name"])
        unique_name = raw_name
        counter = 2
        while unique_name in seen_names:
            unique_name = f"{raw_name}-{counter}"
            counter += 1
        seen_names.add(unique_name)
        node["name"] = unique_name
        all_nodes.append(node)

    if "nodes" in cfg:
        relay_host = str(cfg.get("relay_host", "")).strip()
        relay_queue: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for entry in cfg.get("nodes", []):
            if not entry.get("enabled", True):
                continue
            parsed = resolve_node_entry(entry)
            if not parsed:
                continue
            _add(parsed)
            relay = entry.get("relay") or {}
            if relay.get("enabled") and relay.get("listen_port") and relay_host:
                relay_queue.append((parsed, relay))

        for parsed, relay in relay_queue:
            r_name = relay.get("name") or f"YD-{parsed['name']}"
            _add(parsed, override_server=relay_host, override_port=int(relay["listen_port"]), override_name=r_name)
        return all_nodes

    # Legacy fallback (xray_sources + uri_sources)
    for src in cfg.get("xray_sources", []):
        for n in parse_xray_file(src.get("path", ""), src.get("name")):
            _add(n, src.get("server"), src.get("port"))
    for src in cfg.get("uri_sources", []):
        node = parse_uri(src.get("uri", ""), src.get("name"))
        if node:
            _add(node, src.get("server"), src.get("port"))
    return all_nodes


def build_standalone_clash(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    node_names = [str(n["name"]) for n in nodes]
    return {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "info",
        "ipv6": False,
        "unified-delay": True,
        "tcp-concurrent": True,
        "dns": {
            "enable": True,
            "ipv6": False,
            "enhanced-mode": "fake-ip",
            "fake-ip-range": "198.18.0.1/16",
            "default-nameserver": [
                "223.5.5.5",
                "119.29.29.29",
            ],
            "nameserver": [
                "https://dns.alidns.com/dns-query",
                "https://doh.pub/dns-query",
            ],
            "proxy-server-nameserver": [
                "223.5.5.5",
                "119.29.29.29",
            ],
        },
        "proxies": nodes,
        "proxy-groups": [
            {
                "name": "节点选择",
                "type": "select",
                "proxies": ["自动选择", *node_names, "DIRECT"],
            },
            {
                "name": "自动选择",
                "type": "url-test",
                "proxies": list(node_names),
                "url": "http://www.gstatic.com/generate_204",
                "interval": 300,
                "tolerance": 50,
            },
            {
                "name": "漏网之鱼",
                "type": "select",
                "proxies": ["节点选择", "DIRECT", *node_names],
            },
        ],
        "rules": [
            "GEOIP,LAN,DIRECT,no-resolve",
            "GEOSITE,CN,DIRECT",
            "GEOIP,CN,DIRECT",
            "MATCH,漏网之鱼",
        ],
    }


def fetch_upstream(url: str) -> tuple[dict[str, Any], dict[str, str]]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "clash.meta/1.18.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8")
        headers = {k.lower(): v for k, v in resp.headers.items()}
    parsed = yaml.safe_load(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Upstream subscription is not a valid Clash YAML mapping")
    return parsed, headers


SKIP_GROUP_KEYWORDS = ("direct", "直连", "reject", "拦截", "广告", "adblock")


def merge_upstream_clash(
    upstream_data: dict[str, Any],
    nodes: list[dict[str, Any]],
    prepend: bool = True,
    target_groups: list[str] | None = None,
) -> dict[str, Any]:
    node_names = [str(n["name"]) for n in nodes]
    node_name_set = set(node_names)

    existing_proxies = upstream_data.get("proxies") or []
    filtered_proxies = [
        p for p in existing_proxies if isinstance(p, dict) and str(p.get("name", "")) not in node_name_set
    ]
    upstream_data["proxies"] = (nodes + filtered_proxies) if prepend else (filtered_proxies + nodes)

    groups = upstream_data.get("proxy-groups") or []
    for g in groups:
        if not isinstance(g, dict):
            continue
        g_name = str(g.get("name", ""))
        g_type = str(g.get("type", ""))
        if g_type not in ("select", "url-test", "fallback", "load-balance"):
            continue
        if target_groups is not None:
            if g_name not in target_groups:
                continue
        else:
            lower_name = g_name.lower()
            if any(kw in lower_name for kw in SKIP_GROUP_KEYWORDS):
                continue

        g_proxies = g.get("proxies") or []
        cleaned = [x for x in g_proxies if str(x) not in node_name_set]
        g["proxies"] = (list(node_names) + cleaned) if prepend else (cleaned + list(node_names))

    return upstream_data


def dump_clash_yaml(data: dict[str, Any]) -> str:
    return yaml.dump(
        data,
        Dumper=ClashDumper,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=100000,
    )
