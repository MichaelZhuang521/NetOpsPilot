from pathlib import Path
import sqlite3
from unittest.mock import MagicMock
import pytest
from pilot import audit
from streamlit.testing.v1 import AppTest


@pytest.mark.parametrize("kind", list(audit.PROFILES))
def test_cmdb(tmp_path, monkeypatch, kind):
    db = tmp_path / "devices.db"
    with sqlite3.connect(db) as conn:
        conn.execute("create table devices(id,host,username,password,device_type)")
        conn.execute(
            "insert into devices values (1,'router','operator','dummy',?)", (kind,)
        )
    url = "sqlite:///" + str(db)
    assert audit.devices(url) == {1: ("router", kind)}
    factory = MagicMock()
    monkeypatch.setattr(
        audit, "ReadOnlyFortinet" if kind == "fortinet" else "ConnectHandler", factory
    )
    audit.fetch(url, 1, "router", kind)
    assert factory.call_args.kwargs["password"] == "dummy"
    factory.return_value.__enter__.return_value.send_command.assert_called_once_with(
        audit.PROFILES[kind], read_timeout=120
    )
    with pytest.raises(ValueError):
        audit.fetch(url, 1, "changed", kind)


def test_history(tmp_path):
    archive = audit.Archive(tmp_path)

    def run(value, host="lab"):
        return archive.run("batch", "../", host, "cisco_ios", lambda: value)

    assert run("old") == "首次采集"
    for data in ("", "% Invalid input", "data --More--"):
        assert run(data).startswith("失败")
    assert run("new", "another") == "首次采集"
    assert run("<script>") == "有变更"
    row = archive.history()[0]
    page = (tmp_path / row["diff"]).read_text()
    assert "-old" in page and "+&lt;script&gt;" in page and "<script>" not in page
    assert run("<script>") == "无变化"


def test_dashboard(tmp_path, monkeypatch):
    monkeypatch.delenv("CMDB_URL", raising=False)
    monkeypatch.setenv("AUDIT_DIR", str(tmp_path))
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "dashboard.py"), default_timeout=15
    ).run()
    for expected in ("0", "4"):
        app.button[0].click().run()
        assert not app.exception
        assert app.metric[3].value == expected
    assert len(app.selectbox) == 2


def test_portal(tmp_path, monkeypatch):
    monkeypatch.delenv("CMDB_URL", raising=False)
    monkeypatch.setenv("AUDIT_DIR", str(tmp_path))
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "frontend/Home.py"),
        default_timeout=15,
    ).run()
    app.radio[0].set_value("CMDB 配置巡检").run()
    assert not app.exception
    assert app.button[0].label == "下发采集任务"
