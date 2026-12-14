import re

def analyze_snapshot(snapshot: dict) -> dict:
    raw = snapshot.get("raw", {})
    interfaces = []
    interface_text = raw.get("show interfaces", "")
    # Parse common IOS interface headers and operational state. TextFSM/NTC templates can be added for platform-specific precision.
    chunks = re.split(r"\n(?=[A-Za-z][\w./:-]+ is (?:up|down|administratively down))", interface_text)
    for chunk in chunks:
        m = re.match(r"([^\n]+) is (up|down|administratively down), line protocol is (up|down)", chunk)
        if m:
            interfaces.append({"interface": m.group(1), "admin_oper": m.group(2), "line_protocol": m.group(3),
                               "healthy": m.group(2) == "up" and m.group(3) == "up"})
    cpu_text = raw.get("show processes cpu", "")
    cpu_match = re.search(r"five seconds:\s*(\d+)%", cpu_text, re.I)
    route_text = raw.get("show ip route", raw.get("show route", ""))
    neighbor_text = raw.get("show cdp neighbors detail", raw.get("show lldp neighbors detail", ""))
    arp_text = raw.get("show ip arp", raw.get("show arp", ""))
    risks = []
    down = [i["interface"] for i in interfaces if not i["healthy"]]
    if down: risks.append({"severity": "warning", "finding": f"{len(down)} interfaces are not operationally up", "items": down})
    if cpu_match and int(cpu_match.group(1)) >= 80:
        risks.append({"severity": "critical", "finding": f"CPU five-second utilization is {cpu_match.group(1)}%"})
    return {"device": snapshot.get("name"), "host": snapshot.get("host"), "interfaces": interfaces,
            "cpu_5sec_percent": int(cpu_match.group(1)) if cpu_match else None,
            "route_entries_estimate": sum(1 for line in route_text.splitlines() if line.strip()),
            "neighbor_entries_estimate": len(re.findall(r"Device ID:|System Name:", neighbor_text, re.I)),
            "arp_entries_estimate": max(0, len(arp_text.splitlines()) - 1), "risks": risks,
            "collection_note": "Counters and utilization parsing varies by platform; raw command output is retained for audit."}
