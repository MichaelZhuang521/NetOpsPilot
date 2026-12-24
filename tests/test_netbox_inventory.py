import copy
import json
from pathlib import Path

import pytest

from app.services.netbox_inventory import preview_inventory

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def snapshot():
    return json.loads((ROOT / "examples/netbox/devices.json").read_text())


def test_inventory_site_and_skip_reasons(snapshot):
    result = preview_inventory(snapshot, "sydney")
    assert result["preview_only"] and result["included"] == 2
    hosts = result["inventory"]["all"]["children"]["cisco"]["hosts"]
    assert hosts["demo-syd-access-01"]["ansible_host"] == "192.0.2.10"
    assert hosts["demo-syd-core-01"]["ansible_network_os"] == "cisco.ios.ios"
    assert {r["id"]: r["reason"] for r in result["skipped"]} == {
        103: "not_active", 104: "unsupported_platform", 105: "outside_site", 106: "missing_primary_ipv4"
    }
    existing_health = json.loads((ROOT / "examples/cisco/health_snapshot.json").read_text())
    assert hosts[existing_health["name"]]["ansible_host"] == existing_health["host"]
    assert preview_inventory(snapshot, "melbourne")["included"] == 1
    assert preview_inventory(snapshot, "perth")["included"] == 0


@pytest.mark.parametrize("field,value", [
    ("next", "http://example.invalid/page2"),
    ("previous", "http://example.invalid/page1"),
    ("count", 7),
    ("count", True),
])
def test_complete_snapshot_required(snapshot, field, value):
    snapshot[field] = value
    with pytest.raises(ValueError, match="all pages"):
        preview_inventory(snapshot, "sydney")


def test_duplicate_target_fails_closed(snapshot):
    snapshot["results"][1]["primary_ip4"]["address"] = "192.0.2.10/30"
    with pytest.raises(ValueError, match="Duplicate management address"):
        preview_inventory(snapshot, "sydney")
    snapshot["results"][1]["primary_ip4"]["address"] = "192.0.2.11/24"
    snapshot["results"][1]["name"] = "DEMO-SYD-ACCESS-01"
    with pytest.raises(ValueError, match="Duplicate management address"):
        preview_inventory(snapshot, "sydney")


@pytest.mark.parametrize("value", ["localhost", "cisco", "{{ lookup('env','SECRET') }}", "bad host", "bad..host"])
def test_unsafe_hosts_do_not_enter_inventory(snapshot, value):
    snapshot["results"][0]["name"] = value
    result = preview_inventory(snapshot, "sydney")
    assert result["included"] == 1
    assert {"id": 101, "reason": "unsafe_or_missing_name"} in result["skipped"]
    assert value not in result["inventory"]["all"]["children"]["cisco"]["hosts"]


def test_extra_fields_never_become_ansible_vars(snapshot):
    snapshot["results"][0].update({
        "ansible_password": "should-not-leak", "custom_fields": {"ansible_connection": "local"},
        "comments": "should-not-leak",
    })
    report = preview_inventory(snapshot, "sydney")
    assert "should-not-leak" not in json.dumps(report)
    assert report["inventory"]["all"]["children"]["cisco"]["hosts"]["demo-syd-access-01"]["ansible_connection"] == "ansible.netcommon.network_cli"
    reversed_snapshot = copy.deepcopy(snapshot)
    reversed_snapshot["results"].reverse()
    assert report == preview_inventory(reversed_snapshot, "sydney")


def test_duplicate_id_and_unsafe_ip(snapshot):
    snapshot["results"][0]["primary_ip4"]["address"] = "127.0.0.1/8"
    report = preview_inventory(snapshot, "sydney")
    assert {"id": 101, "reason": "invalid_primary_ipv4"} in report["skipped"]
    snapshot["results"][1]["id"] = 101
    with pytest.raises(ValueError, match="Duplicate device ID"):
        preview_inventory(snapshot, "sydney")


def test_offline_ui():
    from streamlit.testing.v1 import AppTest
    ui = AppTest.from_file(str(ROOT / "frontend/Home.py"), default_timeout=30).run()
    ui.sidebar.radio[0].set_value("NetBox Inventory").run()
    ui.button[0].click().run()
    assert not ui.exception
    assert ui.metric[0].value == "2"



def test_cli_inventory_is_parsed_by_ansible(tmp_path):
    import os
    import shutil
    import subprocess
    import sys

    raw = subprocess.check_output(
        [sys.executable, "-m", "app.services.netbox_inventory", "--snapshot",
         str(ROOT / "examples/netbox/devices.json"), "--site", "sydney", "--inventory-only"],
        cwd=ROOT, text=True,
    )
    path = tmp_path / "inventory.json"
    path.write_text(raw)
    executable = shutil.which("ansible-inventory") or str(Path(sys.executable).parent / "ansible-inventory")
    env = {**os.environ, "ANSIBLE_LOCAL_TEMP": str(tmp_path / "ansible-temp")}
    parsed = json.loads(subprocess.check_output([executable, "-i", str(path), "--list"],
                                               cwd=ROOT, text=True, env=env))
    assert set(parsed["cisco"]["hosts"]) == {"demo-syd-access-01", "demo-syd-core-01"}
    assert parsed["_meta"]["hostvars"]["demo-syd-core-01"]["ansible_host"] == "192.0.2.11"
