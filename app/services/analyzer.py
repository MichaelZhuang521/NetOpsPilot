"""Best-effort IOS/IOS-XE telemetry parsing; missing values stay unknown."""
import re

_INTERFACE = re.compile(
    r"^([A-Za-z][\w./:-]+) is (up|down|administratively down), line protocol is (up|down)",
    re.M,
)


def _counter(chunk, pattern):
    match = re.search(pattern, chunk, re.I)
    return int(match.group(1)) if match else None


def _interfaces(text):
    headers = list(_INTERFACE.finditer(text))
    for index, match in enumerate(headers):
        chunk = text[match.start(): headers[index+1].start() if index+1 < len(headers) else len(text)]
        bandwidth = _counter(chunk, r"\bBW\s+(\d+)\s+Kbit(?:/sec)?")
        rx = _counter(chunk, r"\b(?:\d+\s+(?:second|minute)s?)\s+input rate\s+(\d+)\s+bits/sec")
        tx = _counter(chunk, r"\b(?:\d+\s+(?:second|minute)s?)\s+output rate\s+(\d+)\s+bits/sec")
        def percent(rate):
            return round(rate / (bandwidth * 1000) * 100, 2) if rate is not None and bandwidth else None
        yield {
            "interface": match.group(1), "admin_oper": match.group(2),
            "line_protocol": match.group(3),
            "healthy": match.group(2) == "up" and match.group(3) == "up",
            "bandwidth_kbps": bandwidth,
            "input_bps": rx, "output_bps": tx,
            "input_utilization_percent": percent(rx),
            "output_utilization_percent": percent(tx),
            "input_errors": _counter(chunk, r"(\d+)\s+input errors"),
            "output_errors": _counter(chunk, r"(\d+)\s+output errors"),
            "crc_errors": _counter(chunk, r"(\d+)\s+CRC"),
        }


def analyze_snapshot(snapshot: dict) -> dict:
    raw = snapshot.get("raw", {})
    interfaces = list(_interfaces(raw.get("show interfaces", raw.get("show interface", ""))))
    cpu_text = raw.get("show processes cpu", raw.get("show cpu usage", ""))
    cpu = {}
    for key, pattern in {
        "5sec": r"five seconds:\s*(\d+)%",
        "1min": r"one minute:\s*(\d+)%",
        "5min": r"five minutes:\s*(\d+)%",
    }.items():
        cpu[key] = _counter(cpu_text, pattern)
    route_text = raw.get("show ip route", raw.get("show route", ""))
    neighbor_text = raw.get("show cdp neighbors detail", raw.get("show lldp neighbors detail", ""))
    arp_text = raw.get("show ip arp", raw.get("show arp", ""))
    # Count actual route-prefix lines, not legend, headings or multipath continuations.
    route_prefixes = re.findall(r"^\s*[A-Z][A-Z0-9*+ ]{0,6}\s+(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})(?:\s|$)", route_text, re.M)
    arp_entries = re.findall(r"^\s*(?:Internet\s+)?\d{1,3}(?:\.\d{1,3}){3}\s+", arp_text, re.M)
    # CDP's Device ID and LLDP's System Name are separate platform conventions.
    device_ids = re.findall(r"^\s*Device ID:\s*(\S+)", neighbor_text, re.M | re.I)
    system_names = re.findall(r"^\s*System Name:\s*(\S+)", neighbor_text, re.M | re.I)
    risks = []
    unexpected_down = [i["interface"] for i in interfaces if not i["healthy"] and i["admin_oper"] != "administratively down"]
    if unexpected_down:
        risks.append({"severity":"warning","finding":f"{len(unexpected_down)} interfaces are unexpectedly down","items":unexpected_down})
    for interface in interfaces:
        utilization = [interface[k] for k in ("input_utilization_percent", "output_utilization_percent") if interface[k] is not None]
        if utilization and max(utilization) >= 80:
            risks.append({"severity":"warning","finding":f"{interface['interface']} traffic rate is at least 80% of configured bandwidth"})
        if interface["crc_errors"]:
            risks.append({"severity":"warning","finding":f"{interface['interface']} has cumulative CRC errors; compare successive snapshots"})
    if cpu["5sec"] is not None and cpu["5sec"] >= 80:
        risks.append({"severity":"critical","finding":f"CPU five-second utilization is {cpu['5sec']}%"})
    return {
        "device":snapshot.get("name"), "host":snapshot.get("host"), "interfaces":interfaces,
        "cpu_5sec_percent":cpu["5sec"], "cpu_1min_percent":cpu["1min"], "cpu_5min_percent":cpu["5min"],
        "route_entries_estimate":len(set(route_prefixes)),
        "neighbor_entries_estimate":len(device_ids or system_names),
        "arp_entries_estimate":len(arp_entries),
        "risks":risks,
        "collection_note":"Best-effort IOS/IOS-XE parsing. Missing fields are unknown. Traffic utilization uses configured interface bandwidth, not negotiated line speed. Errors are cumulative, not interval deltas. Routing, neighbor and ARP counts are estimates; review raw output for other platforms.",
    }
