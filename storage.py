"""Config storage (atomic JSON) and SQLite traffic statistics repository."""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from auth import generate_secret, hash_password

TZ_SHANGHAI = timezone(timedelta(hours=8))


def _billed_bytes(rx: int, tx: int, mode: str) -> int:
    if mode == "tx":
        return int(tx)
    if mode == "rx":
        return int(rx)
    return int(rx) + int(tx)


def today_str() -> str:
    return datetime.now(TZ_SHANGHAI).strftime("%Y-%m-%d")


def _parse_iso_day(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return datetime.strptime(val.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _expand_port_configs(ports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand configured ports (splitting proto=='both' into tcp+udp) with normalized metadata."""
    out: list[dict[str, Any]] = []
    for pcfg in ports:
        if "port" not in pcfg or not pcfg.get("port"):
            continue
        proto = str(pcfg.get("proto", "tcp")).lower()
        port = int(pcfg["port"])
        label = str(pcfg.get("label", "")).strip()
        kind = str(pcfg.get("kind", "proxy")).lower()
        if kind not in ("proxy", "service"):
            kind = "proxy"
        source = str(pcfg.get("source", "manual")).lower()
        if source not in ("realm", "manual"):
            source = "manual"
        if proto == "both":
            out.append({
                "proto": "tcp",
                "port": port,
                "label": f"{label} (TCP)" if label else f"TCP/{port}",
                "kind": kind,
                "source": source,
            })
            out.append({
                "proto": "udp",
                "port": port,
                "label": f"{label} (UDP)" if label else f"UDP/{port}",
                "kind": kind,
                "source": source,
            })
        elif proto in ("tcp", "udp"):
            out.append({
                "proto": proto,
                "port": port,
                "label": label or f"{proto.upper()}/{port}",
                "kind": kind,
                "source": source,
            })
    return out


def billing_cycle_start(reset_day: int, ref_date: date | None = None) -> str:
    ref = ref_date or datetime.now(TZ_SHANGHAI).date()
    rd = max(1, min(28, int(reset_day or 1)))
    if ref.day >= rd:
        start = ref.replace(day=rd)
    else:
        first_this_month = ref.replace(day=1)
        prev_month_last = first_this_month - timedelta(days=1)
        start = prev_month_last.replace(day=min(rd, prev_month_last.day))
    return start.strftime("%Y-%m-%d")


class ConfigStore:
    def __init__(self, config_path: Path) -> None:
        self.path = config_path
        self._lock = threading.Lock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)

    def save(self, cfg: dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(self.path)

    def ensure_migrated(self, default_password: str | None = None) -> tuple[dict[str, Any], str | None]:
        """Migrate legacy config.json (xray_sources/uri_sources) to unified nodes + auth."""
        cfg = self.load()
        changed = False
        generated_pw: str | None = None

        if "relay_host" not in cfg:
            # Infer from legacy xray_sources server override if present
            inferred_host = ""
            for s in cfg.get("xray_sources", []):
                if s.get("server"):
                    inferred_host = str(s["server"])
                    break
            cfg["relay_host"] = inferred_host or "127.0.0.1"
            changed = True

        if "relay_port_start" not in cfg:
            cfg["relay_port_start"] = 24431
            changed = True

        if "realm_config_path" not in cfg:
            cfg["realm_config_path"] = "/etc/realm/config.toml"
            changed = True

        if "realm_service_name" not in cfg:
            cfg["realm_service_name"] = "realm.service"
            changed = True

        if "public_base_url" not in cfg:
            cfg["public_base_url"] = ""
            changed = True

        if "github_proxy" not in cfg:
            cfg["github_proxy"] = ""
            changed = True

        auth_cfg = cfg.setdefault("auth", {})
        if not auth_cfg.get("session_secret"):
            auth_cfg["session_secret"] = generate_secret(32)
            changed = True
        if not auth_cfg.get("agent_token"):
            auth_cfg["agent_token"] = generate_secret(24)
            changed = True
        if not auth_cfg.get("password_hash"):
            pw = default_password or secrets.token_urlsafe(12)
            if not default_password:
                generated_pw = pw
            auth_cfg["password_hash"] = hash_password(pw)
            changed = True

        if "nodes" not in cfg:
            nodes: list[dict[str, Any]] = []
            # Pair direct xray_sources with their relay overrides sharing the same path
            relay_by_path: dict[str, dict[str, Any]] = {}
            direct_xray: list[dict[str, Any]] = []
            for src in cfg.get("xray_sources", []):
                if src.get("server") and src.get("port"):
                    relay_by_path[src.get("path", "")] = src
                else:
                    direct_xray.append(src)

            for src in direct_xray:
                path = src.get("path", "")
                rel = relay_by_path.get(path)
                nodes.append(
                    {
                        "id": f"n_{secrets.token_hex(4)}",
                        "name": src.get("name", "node"),
                        "source_type": "xray_file",
                        "path": path,
                        "enabled": True,
                        "relay": {
                            "enabled": bool(rel),
                            "name": rel.get("name", f"YD-{src.get('name', 'node')}") if rel else f"YD-{src.get('name', 'node')}",
                            "listen_port": int(rel["port"]) if rel else None,
                            "protocol": "tcp",
                        },
                    }
                )

            for src in cfg.get("uri_sources", []):
                uri = str(src.get("uri", ""))
                proto = "udp" if uri.lower().startswith(("hysteria2://", "hy2://")) else "tcp"
                nodes.append(
                    {
                        "id": f"n_{secrets.token_hex(4)}",
                        "name": src.get("name", "node"),
                        "source_type": "uri",
                        "uri": uri,
                        "enabled": True,
                        "relay": {
                            "enabled": False,
                            "name": f"YD-{src.get('name', 'node')}",
                            "listen_port": None,
                            "protocol": proto,
                        },
                    }
                )

            cfg["nodes"] = nodes
            changed = True

        if changed:
            self.save(cfg)
        return cfg, generated_pw


class TrafficDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS hosts (
                    host_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'landing',
                    ip TEXT NOT NULL DEFAULT '',
                    nic TEXT NOT NULL DEFAULT '',
                    monthly_quota_gb REAL NOT NULL DEFAULT 0,
                    quota_mode TEXT NOT NULL DEFAULT 'tx',
                    reset_day INTEGER NOT NULL DEFAULT 1,
                    ports_json TEXT NOT NULL DEFAULT '[]',
                    last_seen INTEGER NOT NULL DEFAULT 0,
                    cpu_percent REAL NOT NULL DEFAULT 0,
                    mem_percent REAL NOT NULL DEFAULT 0,
                    load_avg TEXT NOT NULL DEFAULT '',
                    uptime_sec INTEGER NOT NULL DEFAULT 0,
                    agent_version TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS counters (
                    host_id TEXT NOT NULL,
                    metric_key TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    last_raw_rx INTEGER NOT NULL DEFAULT 0,
                    last_raw_tx INTEGER NOT NULL DEFAULT 0,
                    total_rx INTEGER NOT NULL DEFAULT 0,
                    total_tx INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (host_id, metric_key)
                );

                CREATE TABLE IF NOT EXISTS traffic_daily (
                    day TEXT NOT NULL,
                    host_id TEXT NOT NULL,
                    metric_key TEXT NOT NULL,
                    rx_bytes INTEGER NOT NULL DEFAULT 0,
                    tx_bytes INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, host_id, metric_key)
                );

                CREATE INDEX IF NOT EXISTS idx_daily_host_day ON traffic_daily(host_id, day);
                """
            )

    def upsert_host(
        self,
        host_id: str,
        display_name: str | None = None,
        role: str | None = None,
        ip: str | None = None,
        nic: str | None = None,
        monthly_quota_gb: float | None = None,
        quota_mode: str | None = None,
        reset_day: int | None = None,
        ports: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        host_id = host_id.strip()
        if not host_id:
            raise ValueError("host_id is required")
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM hosts WHERE host_id = ?", (host_id,)).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO hosts (host_id, display_name, role, ip, nic, monthly_quota_gb, quota_mode, reset_day, ports_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        host_id,
                        display_name or host_id,
                        role or "landing",
                        ip or "",
                        nic or "",
                        float(monthly_quota_gb or 0),
                        quota_mode or "tx",
                        max(1, min(28, int(reset_day or 1))),
                        json.dumps(ports or [], ensure_ascii=False),
                    ),
                )
            else:
                updates: list[str] = []
                params: list[Any] = []
                if display_name is not None:
                    updates.append("display_name = ?")
                    params.append(display_name)
                if role is not None:
                    updates.append("role = ?")
                    params.append(role)
                if ip is not None:
                    updates.append("ip = ?")
                    params.append(ip)
                if nic is not None:
                    updates.append("nic = ?")
                    params.append(nic)
                if monthly_quota_gb is not None:
                    updates.append("monthly_quota_gb = ?")
                    params.append(float(monthly_quota_gb))
                if quota_mode is not None:
                    updates.append("quota_mode = ?")
                    params.append(quota_mode if quota_mode in ("tx", "rx", "total") else "tx")
                if reset_day is not None:
                    updates.append("reset_day = ?")
                    params.append(max(1, min(28, int(reset_day))))
                if ports is not None:
                    updates.append("ports_json = ?")
                    params.append(json.dumps(ports, ensure_ascii=False))
                if updates:
                    params.append(host_id)
                    conn.execute(f"UPDATE hosts SET {', '.join(updates)} WHERE host_id = ?", params)

            new_row = conn.execute("SELECT * FROM hosts WHERE host_id = ?", (host_id,)).fetchone()
            return self._row_to_host(new_row)

    def delete_host(self, host_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM hosts WHERE host_id = ?", (host_id,))
            conn.execute("DELETE FROM counters WHERE host_id = ?", (host_id,))
            conn.execute("DELETE FROM traffic_daily WHERE host_id = ?", (host_id,))

    def reset_host_counters(self, host_id: str, clear_daily: bool = False) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE counters SET total_rx = 0, total_tx = 0 WHERE host_id = ?",
                (host_id,),
            )
            if clear_daily:
                conn.execute("DELETE FROM traffic_daily WHERE host_id = ?", (host_id,))

    def delete_port_counter(self, host_id: str, metric_key: str) -> None:
        """Delete a historical/retired port counter and its daily history for a host."""
        metric_key = str(metric_key or "").strip()
        if not metric_key.startswith("port:"):
            raise ValueError("Only port metric_key can be deleted")
        with self._lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM counters WHERE host_id = ? AND metric_key = ?",
                (host_id, metric_key),
            )
            conn.execute(
                "DELETE FROM traffic_daily WHERE host_id = ? AND metric_key = ?",
                (host_id, metric_key),
            )

    def ingest_report(self, payload: dict[str, Any], remote_ip: str = "") -> dict[str, Any]:
        host_id = str(payload.get("host_id", "")).strip()
        if not host_id:
            raise ValueError("host_id required")

        now = int(time.time())
        day = today_str()
        nic_data = payload.get("nic") or {}
        nic_name = str(nic_data.get("name", ""))
        sys_data = payload.get("system") or {}
        ports_data = payload.get("ports") or []
        new_uptime = int(sys_data.get("uptime_sec", 0) or 0)

        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM hosts WHERE host_id = ?", (host_id,)).fetchone()
            prev_uptime = int(row["uptime_sec"]) if row is not None else 0
            prev_nic = str(row["nic"] or "") if row is not None else ""
            rebooted = (new_uptime > 0 and prev_uptime > 0 and new_uptime < prev_uptime)
            nic_switched = bool(nic_name and prev_nic and nic_name != prev_nic)

            if row is None:
                # Auto-register newly reporting agent
                default_ports = [
                    {
                        "port": int(p["port"]),
                        "proto": str(p.get("proto", "tcp")).lower(),
                        "label": str(p.get("label") or f"{p.get('proto', 'tcp')}/{p['port']}"),
                    }
                    for p in ports_data
                    if "port" in p
                ]
                conn.execute(
                    """
                    INSERT INTO hosts (
                        host_id, display_name, role, ip, nic, ports_json,
                        last_seen, cpu_percent, mem_percent, load_avg, uptime_sec, agent_version
                    ) VALUES (?, ?, 'landing', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        host_id,
                        str(payload.get("display_name") or host_id),
                        str(payload.get("ip") or remote_ip),
                        nic_name,
                        json.dumps(default_ports, ensure_ascii=False),
                        now,
                        float(sys_data.get("cpu_percent", 0)),
                        float(sys_data.get("mem_percent", 0)),
                        str(sys_data.get("load_avg", "")),
                        new_uptime,
                        str(payload.get("agent_version", "")),
                    ),
                )
                row = conn.execute("SELECT * FROM hosts WHERE host_id = ?", (host_id,)).fetchone()
            else:
                conn.execute(
                    """
                    UPDATE hosts
                    SET last_seen = ?,
                        nic = CASE WHEN ? != '' THEN ? ELSE nic END,
                        ip = CASE WHEN ip = '' AND ? != '' THEN ? ELSE ip END,
                        cpu_percent = ?,
                        mem_percent = ?,
                        load_avg = ?,
                        uptime_sec = ?,
                        agent_version = ?
                    WHERE host_id = ?
                    """,
                    (
                        now,
                        nic_name,
                        nic_name,
                        str(payload.get("ip") or remote_ip),
                        str(payload.get("ip") or remote_ip),
                        float(sys_data.get("cpu_percent", 0)),
                        float(sys_data.get("mem_percent", 0)),
                        str(sys_data.get("load_avg", "")),
                        new_uptime,
                        str(payload.get("agent_version", "")),
                        host_id,
                    ),
                )

            def _apply_counter(
                metric_key: str,
                label: str,
                raw_rx: int,
                raw_tx: int,
                baseline_on_new: bool,
                is_nic: bool = False,
            ):
                raw_rx = max(0, int(raw_rx))
                raw_tx = max(0, int(raw_tx))
                c_row = conn.execute(
                    "SELECT last_raw_rx, last_raw_tx, total_rx, total_tx FROM counters WHERE host_id = ? AND metric_key = ?",
                    (host_id, metric_key),
                ).fetchone()
                if c_row is None:
                    delta_rx = 0 if baseline_on_new else raw_rx
                    delta_tx = 0 if baseline_on_new else raw_tx
                    conn.execute(
                        """
                        INSERT INTO counters (host_id, metric_key, label, last_raw_rx, last_raw_tx, total_rx, total_tx, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (host_id, metric_key, label, raw_rx, raw_tx, delta_rx, delta_tx, now),
                    )
                else:
                    prev_rx, prev_tx = int(c_row["last_raw_rx"]), int(c_row["last_raw_tx"])
                    if is_nic:
                        # Guard against transient 0 readings or NIC switch dumping cumulative boot counters
                        if nic_switched:
                            delta_rx = 0
                            delta_tx = 0
                        elif raw_rx == 0 and raw_tx == 0 and (prev_rx > 0 or prev_tx > 0) and not rebooted:
                            return
                        else:
                            if raw_rx >= prev_rx:
                                delta_rx = raw_rx - prev_rx
                            else:
                                delta_rx = raw_rx if (rebooted or prev_uptime == 0) else 0
                            if raw_tx >= prev_tx:
                                delta_tx = raw_tx - prev_tx
                            else:
                                delta_tx = raw_tx if (rebooted or prev_uptime == 0) else 0
                    else:
                        delta_rx = (raw_rx - prev_rx) if raw_rx >= prev_rx else raw_rx
                        delta_tx = (raw_tx - prev_tx) if raw_tx >= prev_tx else raw_tx
                    conn.execute(
                        """
                        UPDATE counters
                        SET label = CASE WHEN ? != '' THEN ? ELSE label END,
                            last_raw_rx = ?, last_raw_tx = ?,
                            total_rx = total_rx + ?, total_tx = total_tx + ?,
                            updated_at = ?
                        WHERE host_id = ? AND metric_key = ?
                        """,
                        (label, label, raw_rx, raw_tx, delta_rx, delta_tx, now, host_id, metric_key),
                    )

                if delta_rx > 0 or delta_tx > 0:
                    conn.execute(
                        """
                        INSERT INTO traffic_daily (day, host_id, metric_key, rx_bytes, tx_bytes)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(day, host_id, metric_key) DO UPDATE SET
                            rx_bytes = rx_bytes + excluded.rx_bytes,
                            tx_bytes = tx_bytes + excluded.tx_bytes
                        """,
                        (day, host_id, metric_key, delta_rx, delta_tx),
                    )

            # 1. NIC counter (baseline on first sight so pre-existing boot traffic isn't dumped into today)
            if "rx_bytes" in nic_data or "tx_bytes" in nic_data:
                _apply_counter(
                    "nic",
                    nic_name or "nic",
                    int(nic_data.get("rx_bytes", 0)),
                    int(nic_data.get("tx_bytes", 0)),
                    baseline_on_new=True,
                    is_nic=True,
                )

            # 2. Port counters
            configured_ports = json.loads(row["ports_json"] or "[]")
            expanded_cfg = _expand_port_configs(configured_ports)
            label_map = {
                f"port:{p['proto']}:{p['port']}": p["label"]
                for p in expanded_cfg
            }
            for p in ports_data:
                if "port" not in p:
                    continue
                proto = str(p.get("proto", "tcp")).lower()
                port = int(p["port"])
                mkey = f"port:{proto}:{port}"
                label = label_map.get(mkey) or str(p.get("label") or f"{proto.upper()}/{port}")
                _apply_counter(
                    mkey,
                    label,
                    int(p.get("rx_bytes", 0)),
                    int(p.get("tx_bytes", 0)),
                    baseline_on_new=False,
                    is_nic=False,
                )

            return {
                "ok": True,
                "server_time": now,
                "ports": configured_ports,
                "nic": row["nic"],
            }

    def get_dashboard(
        self,
        days: int = 14,
        start_day: str | None = None,
        end_day: str | None = None,
        latest_agent_version: str = "",
    ) -> dict[str, Any]:
        now = int(time.time())
        today_dt = datetime.now(TZ_SHANGHAI).date()
        today = today_dt.strftime("%Y-%m-%d")

        with self._lock, self._connect() as conn:
            bounds_row = conn.execute(
                "SELECT MIN(day) AS min_day, MAX(day) AS max_day FROM traffic_daily"
            ).fetchone()
            earliest_str = (bounds_row["min_day"] if bounds_row and bounds_row["min_day"] else today)
            latest_str = (bounds_row["max_day"] if bounds_row and bounds_row["max_day"] else today)
            earliest_dt = _parse_iso_day(earliest_str) or today_dt

            p_start = _parse_iso_day(start_day)
            p_end = _parse_iso_day(end_day)
            if p_start or p_end:
                end_dt = p_end or today_dt
                start_dt = p_start or min(end_dt, earliest_dt)
                if start_dt > end_dt:
                    start_dt, end_dt = end_dt, start_dt
            elif int(days) <= 0:
                start_dt = min(earliest_dt, today_dt)
                end_dt = today_dt
            else:
                span = max(1, min(3650, int(days)))
                end_dt = today_dt
                start_dt = today_dt - timedelta(days=span - 1)

            if (end_dt - start_dt).days > 3650:
                start_dt = end_dt - timedelta(days=3650)

            range_start_str = start_dt.strftime("%Y-%m-%d")
            range_end_str = end_dt.strftime("%Y-%m-%d")
            range_days = (end_dt - start_dt).days + 1

            host_rows = conn.execute("SELECT * FROM hosts ORDER BY role DESC, host_id ASC").fetchall()
            counter_rows = conn.execute("SELECT * FROM counters").fetchall()
            daily_rows = conn.execute(
                "SELECT day, host_id, metric_key, rx_bytes, tx_bytes FROM traffic_daily WHERE day >= ? AND day <= ? ORDER BY day ASC",
                (range_start_str, range_end_str),
            ).fetchall()

            # Group counters by host_id
            counters_by_host: dict[str, dict[str, dict[str, Any]]] = {}
            for c in counter_rows:
                counters_by_host.setdefault(c["host_id"], {})[c["metric_key"]] = dict(c)

            hosts_out: list[dict[str, Any]] = []
            summary_today_rx = 0
            summary_today_tx = 0
            summary_cycle_rx = 0
            summary_cycle_tx = 0
            summary_today_billed = 0
            summary_cycle_billed = 0
            landing_today_billed = 0
            landing_cycle_billed = 0
            relay_today_billed = 0
            relay_cycle_billed = 0
            online_count = 0
            mode_by_host: dict[str, str] = {}

            for hr in host_rows:
                h = self._row_to_host(hr)
                hid = h["host_id"]
                qmode = h["quota_mode"]
                mode_by_host[hid] = qmode
                online = (now - h["last_seen"]) <= 120 if h["last_seen"] else False
                if online:
                    online_count += 1
                h["online"] = online

                cycle_start = billing_cycle_start(h["reset_day"])
                h["cycle_start"] = cycle_start

                # Aggregate today and cycle stats for this host
                today_map: dict[str, tuple[int, int]] = {}
                cycle_map: dict[str, tuple[int, int]] = {}
                rows_cycle = conn.execute(
                    """
                    SELECT metric_key,
                           SUM(CASE WHEN day = ? THEN rx_bytes ELSE 0 END) AS t_rx,
                           SUM(CASE WHEN day = ? THEN tx_bytes ELSE 0 END) AS t_tx,
                           SUM(rx_bytes) AS c_rx,
                           SUM(tx_bytes) AS c_tx
                    FROM traffic_daily
                    WHERE host_id = ? AND day >= ?
                    GROUP BY metric_key
                    """,
                    (today, today, hid, cycle_start),
                ).fetchall()
                for rc in rows_cycle:
                    mk = rc["metric_key"]
                    today_map[mk] = (int(rc["t_rx"] or 0), int(rc["t_tx"] or 0))
                    cycle_map[mk] = (int(rc["c_rx"] or 0), int(rc["c_tx"] or 0))

                hc = counters_by_host.get(hid, {})
                nic_c = hc.get("nic", {})
                nic_today = today_map.get("nic", (0, 0))
                nic_cycle = cycle_map.get("nic", (0, 0))
                nic_total_rx = int(nic_c.get("total_rx", 0))
                nic_total_tx = int(nic_c.get("total_tx", 0))
                today_billed = _billed_bytes(nic_today[0], nic_today[1], qmode)
                cycle_billed = _billed_bytes(nic_cycle[0], nic_cycle[1], qmode)
                total_billed = _billed_bytes(nic_total_rx, nic_total_tx, qmode)

                h["nic_stats"] = {
                    "today_rx": nic_today[0],
                    "today_tx": nic_today[1],
                    "today_billed": today_billed,
                    "cycle_rx": nic_cycle[0],
                    "cycle_tx": nic_cycle[1],
                    "cycle_billed": cycle_billed,
                    "total_rx": nic_total_rx,
                    "total_tx": nic_total_tx,
                    "total_billed": total_billed,
                }

                # Quota usage calculation
                quota_bytes = int(h["monthly_quota_gb"] * (1024 ** 3)) if h["monthly_quota_gb"] > 0 else 0
                used_bytes = cycle_billed
                h["quota_bytes"] = quota_bytes
                h["quota_used_bytes"] = used_bytes
                h["quota_percent"] = round((used_bytes / quota_bytes) * 100, 2) if quota_bytes > 0 else 0.0

                summary_today_rx += nic_today[0]
                summary_today_tx += nic_today[1]
                summary_cycle_rx += nic_cycle[0]
                summary_cycle_tx += nic_cycle[1]
                summary_today_billed += today_billed
                summary_cycle_billed += cycle_billed
                if h["role"] == "relay":
                    relay_today_billed += today_billed
                    relay_cycle_billed += cycle_billed
                else:
                    landing_today_billed += today_billed
                    landing_cycle_billed += cycle_billed

                # Port breakdown
                port_stats: list[dict[str, Any]] = []
                seen_mkeys: set[str] = set()
                for pcfg in _expand_port_configs(h["ports"]):
                    proto = pcfg["proto"]
                    port = pcfg["port"]
                    mk = f"port:{proto}:{port}"
                    if mk in seen_mkeys:
                        continue
                    seen_mkeys.add(mk)
                    pc = hc.get(mk, {})
                    pt = today_map.get(mk, (0, 0))
                    pcy = cycle_map.get(mk, (0, 0))
                    ptrx, pttx = int(pc.get("total_rx", 0)), int(pc.get("total_tx", 0))
                    port_stats.append(
                        {
                            "metric_key": mk,
                            "port": port,
                            "proto": proto,
                            "label": pcfg["label"] or pc.get("label") or f"{proto.upper()}/{port}",
                            "kind": pcfg["kind"],
                            "source": pcfg["source"],
                            "active": True,
                            "today_rx": pt[0],
                            "today_tx": pt[1],
                            "today_billed": _billed_bytes(pt[0], pt[1], qmode),
                            "cycle_rx": pcy[0],
                            "cycle_tx": pcy[1],
                            "cycle_billed": _billed_bytes(pcy[0], pcy[1], qmode),
                            "total_rx": ptrx,
                            "total_tx": pttx,
                            "total_billed": _billed_bytes(ptrx, pttx, qmode),
                        }
                    )
                # Also include any historical port counters not currently in config
                for mk, pc in hc.items():
                    if mk.startswith("port:") and mk not in seen_mkeys:
                        parts = mk.split(":")
                        pt = today_map.get(mk, (0, 0))
                        pcy = cycle_map.get(mk, (0, 0))
                        ptrx, pttx = int(pc.get("total_rx", 0)), int(pc.get("total_tx", 0))
                        port_stats.append(
                            {
                                "metric_key": mk,
                                "port": int(parts[2]) if len(parts) == 3 else 0,
                                "proto": parts[1] if len(parts) >= 2 else "tcp",
                                "label": pc.get("label") or mk,
                                "kind": "proxy",
                                "source": "historical",
                                "active": False,
                                "today_rx": pt[0],
                                "today_tx": pt[1],
                                "today_billed": _billed_bytes(pt[0], pt[1], qmode),
                                "cycle_rx": pcy[0],
                                "cycle_tx": pcy[1],
                                "cycle_billed": _billed_bytes(pcy[0], pcy[1], qmode),
                                "total_rx": ptrx,
                                "total_tx": pttx,
                                "total_billed": _billed_bytes(ptrx, pttx, qmode),
                            }
                        )

                # Compute proxy vs local-service vs unproxied NIC accounting
                proxy_t_rx = proxy_t_tx = proxy_c_rx = proxy_c_tx = 0
                svc_t_rx = svc_t_tx = svc_c_rx = svc_c_tx = 0
                has_service_ports = False
                for ps in port_stats:
                    if ps["kind"] == "service":
                        has_service_ports = True
                        svc_t_rx += ps["today_rx"]
                        svc_t_tx += ps["today_tx"]
                        svc_c_rx += ps["cycle_rx"]
                        svc_c_tx += ps["cycle_tx"]
                    else:
                        proxy_t_rx += ps["today_rx"]
                        proxy_t_tx += ps["today_tx"]
                        proxy_c_rx += ps["cycle_rx"]
                        proxy_c_tx += ps["cycle_tx"]

                # Every proxy/relay port traverses eth0 twice (client<->server and server<->upstream):
                # client RX enters eth0 RX and exits eth0 TX; client TX enters eth0 RX from upstream and exits eth0 TX.
                proxy_t_sum = proxy_t_rx + proxy_t_tx
                proxy_c_sum = proxy_c_rx + proxy_c_tx
                proxy_t_nic_billed = _billed_bytes(proxy_t_sum, proxy_t_sum, qmode)
                proxy_c_nic_billed = _billed_bytes(proxy_c_sum, proxy_c_sum, qmode)

                mon_t_rx = proxy_t_sum + svc_t_rx
                mon_t_tx = proxy_t_sum + svc_t_tx
                mon_c_rx = proxy_c_sum + svc_c_rx
                mon_c_tx = proxy_c_sum + svc_c_tx
                mon_t_billed = _billed_bytes(mon_t_rx, mon_t_tx, qmode)
                mon_c_billed = _billed_bytes(mon_c_rx, mon_c_tx, qmode)

                unp_t_rx = max(0, nic_today[0] - mon_t_rx)
                unp_t_tx = max(0, nic_today[1] - mon_t_tx)
                unp_t_billed = max(0, today_billed - mon_t_billed)
                unp_c_rx = max(0, nic_cycle[0] - mon_c_rx)
                unp_c_tx = max(0, nic_cycle[1] - mon_c_tx)
                unp_c_billed = max(0, cycle_billed - mon_c_billed)

                nic_c_total = nic_cycle[0] + nic_cycle[1]
                unp_c_total = unp_c_rx + unp_c_tx
                billed_ratio = (unp_c_billed / cycle_billed) if cycle_billed > 0 else 0.0
                total_ratio = (unp_c_total / nic_c_total) if nic_c_total > 0 else 0.0
                gib = 1024 ** 3
                unp_alert = bool(
                    (unp_c_billed >= gib and billed_ratio >= 0.30)
                    or (unp_c_total >= gib and total_ratio >= 0.30)
                )

                h["port_stats"] = port_stats
                h["port_summary"] = {
                    "has_service_ports": has_service_ports,
                    "proxy_today_rx": proxy_t_rx,
                    "proxy_today_tx": proxy_t_tx,
                    "proxy_today_billed": _billed_bytes(proxy_t_rx, proxy_t_tx, qmode),
                    "proxy_today_nic_billed": proxy_t_nic_billed,
                    "proxy_cycle_rx": proxy_c_rx,
                    "proxy_cycle_tx": proxy_c_tx,
                    "proxy_cycle_billed": _billed_bytes(proxy_c_rx, proxy_c_tx, qmode),
                    "proxy_cycle_nic_billed": proxy_c_nic_billed,
                    "service_today_rx": svc_t_rx,
                    "service_today_tx": svc_t_tx,
                    "service_today_billed": _billed_bytes(svc_t_rx, svc_t_tx, qmode),
                    "service_cycle_rx": svc_c_rx,
                    "service_cycle_tx": svc_c_tx,
                    "service_cycle_billed": _billed_bytes(svc_c_rx, svc_c_tx, qmode),
                    "unproxied_today_rx": unp_t_rx,
                    "unproxied_today_tx": unp_t_tx,
                    "unproxied_today_billed": unp_t_billed,
                    "unproxied_cycle_rx": unp_c_rx,
                    "unproxied_cycle_tx": unp_c_tx,
                    "unproxied_cycle_billed": unp_c_billed,
                    "unproxied_cycle_ratio": round(max(billed_ratio, total_ratio) * 100, 1),
                    "unproxied_alert": unp_alert,
                }
                hosts_out.append(h)

            # Build daily series (NIC per day across all hosts + per host)
            all_days = [
                (start_dt + timedelta(days=i)).strftime("%Y-%m-%d")
                for i in range(range_days)
            ]
            series_total: dict[str, dict[str, int]] = {d: {"rx": 0, "tx": 0, "billed": 0} for d in all_days}
            series_by_host: dict[str, dict[str, dict[str, int]]] = {}
            for dr in daily_rows:
                if dr["metric_key"] != "nic":
                    continue
                d = dr["day"]
                if d in series_total:
                    hid = dr["host_id"]
                    rx = int(dr["rx_bytes"] or 0)
                    tx = int(dr["tx_bytes"] or 0)
                    billed = _billed_bytes(rx, tx, mode_by_host.get(hid, "tx"))
                    series_total[d]["rx"] += rx
                    series_total[d]["tx"] += tx
                    series_total[d]["billed"] += billed
                    series_by_host.setdefault(
                        hid, {dd: {"rx": 0, "tx": 0, "billed": 0} for dd in all_days}
                    )[d] = {"rx": rx, "tx": tx, "billed": billed}

            return {
                "latest_agent_version": latest_agent_version,
                "date_bounds": {
                    "earliest": earliest_str,
                    "latest": latest_str,
                },
                "range": {
                    "start": range_start_str,
                    "end": range_end_str,
                    "days": range_days,
                },
                "summary": {
                    "hosts_total": len(hosts_out),
                    "hosts_online": online_count,
                    "today_rx": summary_today_rx,
                    "today_tx": summary_today_tx,
                    "today_billed": summary_today_billed,
                    "cycle_rx": summary_cycle_rx,
                    "cycle_tx": summary_cycle_tx,
                    "cycle_billed": summary_cycle_billed,
                    "landing_today_billed": landing_today_billed,
                    "landing_cycle_billed": landing_cycle_billed,
                    "relay_today_billed": relay_today_billed,
                    "relay_cycle_billed": relay_cycle_billed,
                },
                "hosts": hosts_out,
                "daily_series": [
                    {
                        "day": d,
                        "rx": series_total[d]["rx"],
                        "tx": series_total[d]["tx"],
                        "billed": series_total[d]["billed"],
                    }
                    for d in all_days
                ],
                "daily_by_host": {
                    hid: [
                        {"day": d, "rx": m[d]["rx"], "tx": m[d]["tx"], "billed": m[d]["billed"]}
                        for d in all_days
                    ]
                    for hid, m in series_by_host.items()
                },
            }

    def get_subscription_userinfo(self, scope: str = "landing") -> dict[str, Any] | None:
        """Build Clash/Mihomo `subscription-userinfo` header from monitored hosts respecting each host's quota_mode."""
        scope = str(scope or "landing").strip()
        if scope == "off":
            return None
        dash = self.get_dashboard(days=1)
        hosts = dash["hosts"]
        if scope == "landing":
            selected = [h for h in hosts if h.get("role") != "relay"]
        elif scope == "relay":
            selected = [h for h in hosts if h.get("role") == "relay"]
        elif scope == "all":
            selected = list(hosts)
        else:
            selected = [h for h in hosts if h.get("host_id") == scope]
            if not selected:
                selected = [h for h in hosts if h.get("role") != "relay"]

        if not selected:
            return None

        upload = 0
        download = 0
        total = 0
        for h in selected:
            nic = h.get("nic_stats") or {}
            c_rx = int(nic.get("cycle_rx", 0))
            c_tx = int(nic.get("cycle_tx", 0))
            mode = h.get("quota_mode", "tx")
            if mode == "tx":
                download += c_tx
            elif mode == "rx":
                upload += c_rx
            else:
                upload += c_rx
                download += c_tx
            total += int(h.get("quota_bytes", 0))

        header = f"upload={upload}; download={download}; total={total}"
        return {
            "scope": scope,
            "upload": upload,
            "download": download,
            "used": upload + download,
            "total": total,
            "header": header,
        }

    @staticmethod
    def _row_to_host(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "host_id": row["host_id"],
            "display_name": row["display_name"],
            "role": row["role"],
            "ip": row["ip"],
            "nic": row["nic"],
            "monthly_quota_gb": float(row["monthly_quota_gb"]),
            "quota_mode": row["quota_mode"],
            "reset_day": int(row["reset_day"]),
            "ports": json.loads(row["ports_json"] or "[]"),
            "last_seen": int(row["last_seen"]),
            "cpu_percent": float(row["cpu_percent"]),
            "mem_percent": float(row["mem_percent"]),
            "load_avg": row["load_avg"],
            "uptime_sec": int(row["uptime_sec"]),
            "agent_version": row["agent_version"],
        }
