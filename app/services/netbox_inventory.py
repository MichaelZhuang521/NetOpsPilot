"""Offline, allowlisted NetBox device snapshot to Ansible inventory converter.

No API calls, credentials, inventory execution or device connections.
"""
import argparse
from ipaddress import IPv4Interface
import json
from pathlib import Path
import re
import sys

SITE = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}")
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,126}[A-Za-z0-9])?")
PLATFORMS = {"cisco-ios": "cisco.ios.ios", "cisco-ios-xe": "cisco.ios.ios"}
RESERVED_HOSTS = {"all", "ungrouped", "cisco", "localhost", "localhost.localdomain"}


def _field(record, key, nested):
    value = record.get(key)
    return value.get(nested) if isinstance(value, dict) else None


def preview_inventory(snapshot, site):
    """Build a static Ansible inventory and a reason for every excluded record.

    Accept a complete local NetBox /api/dcim/devices/ response. Fail closed for
    pagination, duplicates and malformed envelope; ignore non-allowlisted fields.
    """
    if not isinstance(site, str) or not SITE.fullmatch(site):
        raise ValueError("Choose one valid NetBox site slug")
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("results"), list):
        raise ValueError("Expected a NetBox paginated devices response")
    rows = snapshot["results"]
    if ("next" not in snapshot or "previous" not in snapshot
            or snapshot.get("next") is not None or snapshot.get("previous") is not None
            or type(snapshot.get("count")) is not int or snapshot["count"] != len(rows)):
        raise ValueError("Snapshot must include all pages (count equals results length, no next/previous)")
    if len(rows) > 5000:
        raise ValueError("Snapshot exceeds the 5000-device preview limit")

    hosts, skipped, seen_ids, seen_names, seen_addresses = {}, [], set(), set(), set()
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0:
            raise ValueError("Every device record requires a positive integer ID")
        ident = row["id"]
        if ident in seen_ids:
            raise ValueError("Duplicate device ID in snapshot")
        seen_ids.add(ident)

        reason = None
        name = row.get("name")
        address = None
        platform = _field(row, "platform", "slug")
        if _field(row, "site", "slug") != site:
            reason = "outside_site"
        elif _field(row, "status", "value") != "active":
            reason = "not_active"
        elif not isinstance(platform, str) or platform not in PLATFORMS:
            reason = "unsupported_platform"
        elif (not isinstance(name, str) or not HOST.fullmatch(name)
              or name.lower() in RESERVED_HOSTS or ".." in name):
            reason = "unsafe_or_missing_name"
        else:
            raw_ip = _field(row, "primary_ip4", "address")
            if not isinstance(raw_ip, str) or "/" not in raw_ip:
                reason = "missing_primary_ipv4"
            else:
                try:
                    ip = IPv4Interface(raw_ip).ip
                    if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local or str(ip) == "255.255.255.255":
                        raise ValueError("Unusable management address")
                    address = str(ip)
                except ValueError:
                    reason = "invalid_primary_ipv4"
        if reason:
            skipped.append({"id": ident, "reason": reason})
            continue

        if name.lower() in seen_names or address in seen_addresses:
            raise ValueError("Duplicate management address or case-insensitive device name in eligible inventory")
        seen_names.add(name.lower())
        seen_addresses.add(address)
        hosts[name] = {
            "ansible_host": address,
            "ansible_network_os": PLATFORMS[platform],
            "ansible_connection": "ansible.netcommon.network_cli",
            "netbox_device_id": ident,
        }

    inventory = {"all": {"children": {"cisco": {"hosts": dict(sorted(hosts.items()))}}}}
    return {
        "preview_only": True,
        "site": site,
        "count": len(rows),
        "included": len(hosts),
        "skipped": sorted(skipped, key=lambda row: row["id"]),
        "inventory": inventory,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--inventory-only", action="store_true",
                        help="Print the static Ansible inventory instead of the review with exclusion reasons")
    args = parser.parse_args()
    try:
        if args.snapshot.stat().st_size > 10_000_000:
            raise ValueError("Snapshot exceeds 10 MB preview limit")
        report = preview_inventory(json.loads(args.snapshot.read_text(encoding="utf-8")), args.site)
        print(json.dumps(report["inventory"] if args.inventory_only else report, indent=2))
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"Inventory preview failed: {exc}\n")


if __name__ == "__main__":
    main()
