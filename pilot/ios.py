"""Read-only IOS snapshots and a narrowly scoped NTP change."""

import re
from ipaddress import IPv4Address
from getpass import getpass
import argparse
import json
from netmiko import ConnectHandler

COMMANDS = {
    "interfaces": "show ip interface brief",
    "cpu": "show processes cpu",
    "version": "show version",
}


def analyze(interfaces, cpu, version=""):
    ports = []
    warnings = []
    for line in interfaces.splitlines():
        match = re.fullmatch(
            r"\s*(\S+)\s+\S+\s+(?:YES|NO)\s+\S+\s+(administratively down|up|down|reset)\s+(up|down)\s*",
            line,
        )
        if match:
            name, status, protocol = match.groups()
            ports.append(dict(name=name, status=status, protocol=protocol))
            if status != "administratively down" and (status, protocol) != ("up", "up"):
                warnings.append(f"{name} {status}/{protocol}")
        elif re.search(r"\s(?:YES|NO)\s", line):
            warnings.append("Unrecognized interface row")
    if not ports:
        warnings.append("Interface data unavailable")
    match = re.search(r"five seconds:\s*(\d+)%", cpu)
    percent = int(match[1]) if match and int(match[1]) <= 100 else None
    if percent is None:
        warnings.append("CPU data unavailable")
    elif percent >= 80:
        warnings.append("High CPU")
    return dict(
        interfaces=ports,
        cpu_percent=percent,
        warnings=warnings,
        uptime=next(
            (s.strip() for s in version.splitlines() if " uptime is " in s), None
        ),
    )


def collect(connection):
    return analyze(**{k: connection.send_command(v) for k, v in COMMANDS.items()})


def plan(server):
    ip = IPv4Address(server)
    if ip.is_multicast or ip.is_unspecified or ip.is_loopback or ip.is_reserved:
        raise ValueError("Expected a unicast NTP address")
    return f"ntp server {ip}"


def configure(connection, server):
    command = plan(server)

    def present():
        output = connection.send_command("show running-config | include ^ntp server")
        if "%" in output:
            raise RuntimeError("Cannot inspect NTP configuration")
        return any(row.split()[:3] == command.split() for row in output.splitlines())

    if present():
        return {"changed": False}
    connection.send_config_set([command], error_pattern=r"(?m)^\s*%")
    if not present():
        raise RuntimeError("NTP configuration was not verified")
    return {"changed": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host", type=IPv4Address)
    parser.add_argument("username")
    parser.add_argument("--ntp")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.ntp is not None:
        print(plan(args.ntp))
        if not args.apply:
            return
    elif args.apply:
        parser.error("--apply requires --ntp")
    with ConnectHandler(
        device_type="cisco_ios",
        host=str(args.host),
        username=args.username,
        password=getpass(),
        ssh_strict=True,
        system_host_keys=True,
    ) as conn:
        print(
            json.dumps(
                configure(conn, args.ntp) if args.ntp else collect(conn), indent=2
            )
        )


if __name__ == "__main__":
    main()
