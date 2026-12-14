"""Configuration snapshots. The CMDB is read only; audit history is local."""

import difflib
import html
import re
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from netmiko import ConnectHandler
from netmiko.fortinet.fortinet_ssh import FortinetSSH
from sqlalchemy import create_engine, text

PROFILES = {
    "cisco_ios": "show running-config",
    "cisco_nxos": "show running-config",
    "cisco_asa": "show running-config",
    "juniper_junos": "show configuration | display set | no-more",
    "paloalto_panos": "show config running",
    "fortinet": "show full-configuration",
}
ALIASES = {
    "cisco": "cisco_ios",
    "juniper": "juniper_junos",
    "palo alto": "paloalto_panos",
    "fortigate": "fortinet",
}


class ReadOnlyFortinet(FortinetSSH):
    def disable_paging(self, *args, **kwargs):
        return ""

    def cleanup(self, command="exit"):
        # Skip FortinetSSH's global console restore as we never changed it.
        self.write_channel(command + self.RETURN)


def devices(url):
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as db:
            rows = db.execute(
                text("SELECT id,host,device_type FROM devices ORDER BY id")
            )
            result = {}
            for key, host, kind in rows:
                if key is None or key in result:
                    raise ValueError("Invalid device id")
                name = str(kind).strip().lower()
                result[key] = (host, ALIASES.get(name, name))
            return result
    finally:
        engine.dispose()


def fetch(url, key, host, kind):
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as db:
            row = db.execute(
                text(
                    "SELECT host,username,password,device_type FROM devices WHERE id=:id"
                ),
                {"id": key},
            ).one()
            name = row.device_type.strip().lower()
            if (
                row.host != host
                or ALIASES.get(name, name) != kind
                or not all((host, row.username, row.password))
            ):
                raise ValueError("Refresh inventory")
            connect = ReadOnlyFortinet if kind == "fortinet" else ConnectHandler
            with connect(
                host=host,
                username=row.username,
                password=row.password,
                device_type=kind,
                ssh_strict=True,
                system_host_keys=True,
                conn_timeout=10,
            ) as session:
                return session.send_command(PROFILES[kind], read_timeout=120)
    finally:
        engine.dispose()


def report(before, after):
    lines = difflib.unified_diff(
        before.splitlines(), after.splitlines(), "上次成功采集", "本次采集", lineterm=""
    )
    body = []
    for line in lines:
        cls = {"+": "add", "-": "del", "@": "loc"}.get(line[:1], "ctx")
        body.append(f'<div class="{cls}">{html.escape(line)}</div>')
    return (
        """<!doctype html><html lang="zh"><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>配置差异</title><style>body{font:14px/1.6 monospace;color:#172733;background:white}
    div{white-space:pre-wrap;overflow-wrap:anywhere;padding:0 8px}
    .add{background:#d8f8e5}.del{background:#ffe1df}.loc{background:#deefff}</style><body>"""
        + ("".join(body) or "配置无变化")
        + "</body></html>"
    )


class Archive:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / "history.db"
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS history(
            batch TEXT, device TEXT, host TEXT, kind TEXT, status TEXT,
            snapshot TEXT, diff TEXT, previous TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)"""
            )

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(r) for r in db.execute("SELECT * FROM history ORDER BY rowid DESC")
            ]

    def run(self, batch, key, host, kind, reader):
        snapshot = diff = previous = None
        try:
            command = PROFILES[kind]
            folder = self.root / uuid.uuid4().hex
            folder.mkdir(mode=0o700)
            (folder / "inspect.cli").write_text(command + "\n", encoding="utf8")
            output = reader().replace("\r\n", "\n")
            if not output.strip() or re.search(
                r"(?im)--\s*more\s*--|^\s*(?:% ?(?:invalid|incomplete|ambiguous|authorization|error)|error:|permission denied|invalid syntax|command fail|syntax error|unknown command)",
                output,
            ):
                raise ValueError("Invalid output")
        except Exception as exc:
            status = "失败 · " + type(exc).__name__
        else:
            status = "首次采集"
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if status == "首次采集":
                last = db.execute(
                    """SELECT snapshot FROM history WHERE device=? AND host=? AND kind=?
                AND snapshot IS NOT NULL ORDER BY rowid DESC LIMIT 1""",
                    (str(key), host, kind),
                ).fetchone()
                file = folder / "running.txt"
                file.write_text(output, encoding="utf8")
                snapshot = str(file.relative_to(self.root))
                if last:
                    previous = last[0]
                    before = (self.root / previous).read_text(encoding="utf8")
                    status = (
                        "有变更"
                        if before.splitlines() != output.splitlines()
                        else "无变化"
                    )
                    page = folder / "diff.html"
                    page.write_text(report(before, output), encoding="utf8")
                    diff = str(page.relative_to(self.root))
            db.execute(
                "INSERT INTO history(batch,device,host,kind,status,snapshot,diff,previous) VALUES(?,?,?,?,?,?,?,?)",
                (batch, str(key), host, kind, status, snapshot, diff, previous),
            )
        return status
