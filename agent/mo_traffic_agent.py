#!/usr/bin/env python3
"""
MoSubPanel Lightweight Traffic Agent (Python 3 stdlib only, zero dependencies).
Collects:
  1. Primary NIC RX/TX bytes from /proc/net/dev
  2. Per-port TCP/UDP RX/TX bytes via isolated iptables/ip6tables mangle chains
     (pure byte counting - NEVER interferes with firewall filter/NAT rules!)
  3. Lightweight system metrics (CPU%, Memory%, LoadAvg, Uptime)
Reports periodically over HTTPS to MoSubPanel and hot-syncs watched ports from server response.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

AGENT_VERSION = "1.0.2"
CHAIN_IN = "MO_ACCT_IN"
CHAIN_OUT = "MO_ACCT_OUT"
CHAIN_CHECK_EVERY = 10  # Re-verify iptables chains every N cycles (~5 min at 30s interval)

_running = True


def _handle_signal(signum, frame):
    global _running
    _running = False


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


def detect_default_nic() -> str:
    try:
        out = subprocess.check_output(["ip", "route", "show", "default"], text=True, timeout=5)
        m = re.search(r"\bdev\s+(\S+)", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    # Fallback: first non-lo interface in /proc/net/dev
    try:
        with open("/proc/net/dev", "r", encoding="utf-8") as f:
            for line in f.readlines()[2:]:
                if ":" in line:
                    iface = line.split(":", 1)[0].strip()
                    if iface and iface != "lo" and not iface.startswith(("docker", "br-", "veth")):
                        return iface
    except Exception:
        pass
    return "eth0"


def read_nic_bytes(nic: str) -> tuple[int, int] | None:
    try:
        with open("/proc/net/dev", "r", encoding="utf-8") as f:
            for line in f.readlines()[2:]:
                if ":" not in line:
                    continue
                iface, rest = line.split(":", 1)
                if iface.strip() == nic:
                    cols = rest.split()
                    return int(cols[0]), int(cols[8])
    except Exception:
        pass
    return None


class CpuSampler:
    def __init__(self) -> None:
        self._prev: tuple[int, int] | None = None

    def sample(self) -> float:
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                parts = f.readline().split()[1:]
            vals = [int(x) for x in parts]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            if self._prev is None:
                self._prev = (idle, total)
                return 0.0
            d_idle = idle - self._prev[0]
            d_total = total - self._prev[1]
            self._prev = (idle, total)
            if d_total <= 0:
                return 0.0
            return round((1.0 - d_idle / d_total) * 100.0, 1)
        except Exception:
            return 0.0


def read_system_metrics(cpu_sampler: CpuSampler) -> dict[str, Any]:
    mem_pct = 0.0
    try:
        meminfo: dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if ":" in line:
                    k, v = line.split(":", 1)
                    meminfo[k.strip()] = int(v.strip().split()[0])
        total = meminfo.get("MemTotal", 0)
        avail = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
        if total > 0:
            mem_pct = round(((total - avail) / total) * 100.0, 1)
    except Exception:
        pass

    load_avg = ""
    try:
        with open("/proc/loadavg", "r", encoding="utf-8") as f:
            parts = f.read().split()
            load_avg = " ".join(parts[:3])
    except Exception:
        pass

    uptime_sec = 0
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as f:
            uptime_sec = int(float(f.read().split()[0]))
    except Exception:
        pass

    return {
        "cpu_percent": cpu_sampler.sample(),
        "mem_percent": mem_pct,
        "load_avg": load_avg,
        "uptime_sec": uptime_sec,
    }


def _ipt_bins() -> list[str]:
    bins: list[str] = []
    for name in ("iptables", "ip6tables"):
        path = shutil.which(name)
        if path:
            bins.append(path)
    return bins


def _run_ipt(bin_path: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [bin_path, "-w", "5", "-t", "mangle", *args],
        capture_output=True,
        text=True,
        timeout=10,
    )


def ensure_accounting_chains(ports: list[dict[str, Any]]) -> None:
    """Ensure MO_ACCT_IN / MO_ACCT_OUT chains exist in mangle table and match desired ports."""
    desired: set[tuple[str, int]] = set()
    for p in ports:
        proto = str(p.get("proto", "tcp")).lower()
        port = int(p["port"])
        if proto == "both":
            desired.add(("tcp", port))
            desired.add(("udp", port))
        elif proto in ("tcp", "udp"):
            desired.add((proto, port))

    for bin_path in _ipt_bins():
        # Create chains if absent
        for chain, parent in ((CHAIN_IN, "INPUT"), (CHAIN_OUT, "OUTPUT")):
            _run_ipt(bin_path, ["-N", chain])
            chk = _run_ipt(bin_path, ["-C", parent, "-j", chain])
            if chk.returncode != 0:
                _run_ipt(bin_path, ["-I", parent, "1", "-j", chain])

        # Reconcile rules without flushing existing counters!
        existing_in = _list_chain_rules(bin_path, CHAIN_IN, "dpt")
        existing_out = _list_chain_rules(bin_path, CHAIN_OUT, "spt")

        for proto, port in desired:
            if (proto, port) not in existing_in:
                _run_ipt(bin_path, ["-A", CHAIN_IN, "-p", proto, "--dport", str(port)])
            if (proto, port) not in existing_out:
                _run_ipt(bin_path, ["-A", CHAIN_OUT, "-p", proto, "--sport", str(port)])

        for proto, port in existing_in - desired:
            _run_ipt(bin_path, ["-D", CHAIN_IN, "-p", proto, "--dport", str(port)])
        for proto, port in existing_out - desired:
            _run_ipt(bin_path, ["-D", CHAIN_OUT, "-p", proto, "--sport", str(port)])


_PROTO_MAP = {"tcp": "tcp", "udp": "udp", "6": "tcp", "17": "udp"}


def _parse_ipt_line(line: str, kind: str) -> tuple[str, int, int] | None:
    """Parse an `iptables -L -n -v -x` line -> (proto, port, bytes) or None."""
    cols = line.split()
    if len(cols) < 4:
        return None
    try:
        nbytes = int(cols[1])
    except ValueError:
        return None
    # Match e.g. 'tcp dpt:443' or 'udp spt:37294' (works on iptables-legacy, iptables-nft, ip6tables)
    m = re.search(rf"\b(tcp|udp)\s+{kind}:(\d+)\b", line, re.IGNORECASE)
    if m:
        return m.group(1).lower(), int(m.group(2)), nbytes
    # Fallback: numeric or named proto column + bare dpt:/spt:
    m2 = re.search(rf"\b{kind}:(\d+)\b", line)
    if not m2:
        return None
    for c in cols[2:5]:
        mapped = _PROTO_MAP.get(c.lower())
        if mapped:
            return mapped, int(m2.group(1)), nbytes
    return None


def _list_chain_rules(bin_path: str, chain: str, kind: str) -> set[tuple[str, int]]:
    rules: set[tuple[str, int]] = set()
    res = _run_ipt(bin_path, ["-L", chain, "-n", "-v", "-x"])
    if res.returncode != 0:
        return rules
    for line in res.stdout.splitlines()[2:]:
        parsed = _parse_ipt_line(line, kind)
        if parsed:
            rules.add((parsed[0], parsed[1]))
    return rules


def chains_intact(ports: list[dict[str, Any]]) -> bool:
    """Fast check whether MO_ACCT_IN/MO_ACCT_OUT chains and jumps still exist."""
    if not ports:
        return True
    bins = _ipt_bins()
    if not bins:
        return True
    for bin_path in bins:
        for chain, parent in ((CHAIN_IN, "INPUT"), (CHAIN_OUT, "OUTPUT")):
            chk = _run_ipt(bin_path, ["-C", parent, "-j", chain])
            if chk.returncode != 0:
                return False
    return True


def read_port_counters(ports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rx_map: dict[tuple[str, int], int] = {}
    tx_map: dict[tuple[str, int], int] = {}
    chain_missing = False

    for bin_path in _ipt_bins():
        for chain, kind, target_map in (
            (CHAIN_IN, "dpt", rx_map),
            (CHAIN_OUT, "spt", tx_map),
        ):
            res = _run_ipt(bin_path, ["-L", chain, "-n", "-v", "-x"])
            if res.returncode != 0:
                chain_missing = True
                continue
            for line in res.stdout.splitlines()[2:]:
                parsed = _parse_ipt_line(line, kind)
                if parsed:
                    key = (parsed[0], parsed[1])
                    target_map[key] = target_map.get(key, 0) + parsed[2]

    if chain_missing and ports:
        print("[warn] iptables accounting chain missing; rebuilding", flush=True)
        ensure_accounting_chains(ports)

    results: list[dict[str, Any]] = []
    expanded: list[tuple[str, int, str]] = []
    for p in ports:
        proto = str(p.get("proto", "tcp")).lower()
        port = int(p["port"])
        label = str(p.get("label", ""))
        if proto == "both":
            expanded.append(("tcp", port, f"{label} (TCP)" if label else f"TCP/{port}"))
            expanded.append(("udp", port, f"{label} (UDP)" if label else f"UDP/{port}"))
        elif proto in ("tcp", "udp"):
            expanded.append((proto, port, label or f"{proto.upper()}/{port}"))

    for proto, port, label in expanded:
        results.append(
            {
                "proto": proto,
                "port": port,
                "label": label,
                "rx_bytes": rx_map.get((proto, port), 0),
                "tx_bytes": tx_map.get((proto, port), 0),
            }
        )
    return results


def parse_ports_arg(ports_str: str) -> list[dict[str, Any]]:
    """Parse CLI --ports like 'tcp:443:US-GC-01,udp:37294:US-GC-02'."""
    out: list[dict[str, Any]] = []
    if not ports_str:
        return out
    for item in ports_str.split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":", 2)
        if len(parts) >= 2:
            proto = parts[0].strip().lower()
            port = int(parts[1].strip())
            label = parts[2].strip() if len(parts) == 3 else f"{proto.upper()}/{port}"
            out.append({"proto": proto, "port": port, "label": label})
    return out


def send_report(
    server_url: str,
    token: str,
    payload: dict[str, Any],
    insecure: bool = False,
) -> dict[str, Any] | None:
    url = server_url.rstrip("/") + "/api/agent/report"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Agent-Token": token,
            "User-Agent": f"MoTrafficAgent/{AGENT_VERSION}",
        },
        method="POST",
    )
    ctx = ssl._create_unverified_context() if insecure else None
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"[warn] report HTTP {e.code}: {err_body[:200]}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[warn] report error: {e}", file=sys.stderr, flush=True)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="MoSubPanel Traffic Agent")
    ap.add_argument("--config", default="/etc/mo-traffic-agent/config.json", help="JSON config file path")
    ap.add_argument("--server", default="", help="Panel base URL (e.g. https://sub.20200103.xyz)")
    ap.add_argument("--token", default="", help="Agent auth token")
    ap.add_argument("--host-id", default="", help="Unique host ID (e.g. googleus)")
    ap.add_argument("--display-name", default="", help="Display name")
    ap.add_argument("--nic", default="", help="Network interface (auto-detected if empty)")
    ap.add_argument("--ports", default="", help="Initial ports: proto:port:label,...")
    ap.add_argument("--interval", type=int, default=30, help="Report interval seconds")
    ap.add_argument("--insecure", action="store_true", help="Skip TLS cert verify")
    args = ap.parse_args()

    cfg: dict[str, Any] = {}
    cfg_path = Path(args.config)
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[warn] failed to load {cfg_path}: {e}", file=sys.stderr, flush=True)

    server = args.server or cfg.get("server", "")
    token = args.token or cfg.get("token", "")
    host_id = args.host_id or cfg.get("host_id", "") or socket.gethostname()
    display_name = args.display_name or cfg.get("display_name", "") or host_id
    nic = args.nic or cfg.get("nic", "") or detect_default_nic()
    interval = max(10, int(args.interval or cfg.get("interval", 30)))
    insecure = bool(args.insecure or cfg.get("insecure", False))

    ports: list[dict[str, Any]] = parse_ports_arg(args.ports) if args.ports else list(cfg.get("ports", []))

    if not server or not token:
        print("[error] --server and --token (or config.json) are required", file=sys.stderr)
        sys.exit(1)

    print(
        f"[info] MoTrafficAgent v{AGENT_VERSION} started: host_id={host_id}, nic={nic}, interval={interval}s, ports={len(ports)}",
        flush=True,
    )

    cpu_sampler = CpuSampler()
    cpu_sampler.sample()  # Prime baseline

    ensure_accounting_chains(ports)
    tick = 0

    while _running:
        tick += 1
        if ports and tick % CHAIN_CHECK_EVERY == 0 and not chains_intact(ports):
            print("[warn] iptables accounting jump missing; rebuilding", flush=True)
            ensure_accounting_chains(ports)

        nic_sample = read_nic_bytes(nic)
        port_stats = read_port_counters(ports)
        sys_metrics = read_system_metrics(cpu_sampler)

        payload: dict[str, Any] = {
            "host_id": host_id,
            "display_name": display_name,
            "agent_version": AGENT_VERSION,
            "ports": port_stats,
            "system": sys_metrics,
        }
        if nic_sample is not None:
            payload["nic"] = {"name": nic, "rx_bytes": nic_sample[0], "tx_bytes": nic_sample[1]}
        else:
            print(f"[warn] NIC '{nic}' not found in /proc/net/dev; skipping NIC sample", file=sys.stderr, flush=True)

        resp = send_report(server, token, payload, insecure=insecure)
        if resp and resp.get("ok"):
            # Hot-sync watched ports pushed by panel
            srv_ports = resp.get("ports")
            if isinstance(srv_ports, list) and srv_ports != ports:
                ports = srv_ports
                ensure_accounting_chains(ports)
                print(f"[info] synced {len(ports)} watched ports from panel", flush=True)
            srv_nic = resp.get("nic")
            if isinstance(srv_nic, str) and srv_nic and srv_nic != nic:
                nic = srv_nic
                print(f"[info] switched NIC to {nic}", flush=True)

        # Sleep in 1s chunks for fast signal shutdown
        for _ in range(interval):
            if not _running:
                break
            time.sleep(1)

    print("[info] MoTrafficAgent stopped gracefully", flush=True)


if __name__ == "__main__":
    main()
