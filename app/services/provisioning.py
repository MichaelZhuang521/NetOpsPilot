"""Generate a strictly validated Cisco IOS/IOS-XE change candidate."""
from ipaddress import IPv4Address, IPv4Network
import re
from uuid import uuid4

from app.models.schemas import ChangeRequest

ALLOWED = {"vlan", "interface", "static_route", "security_policy"}


def _exact_parameters(parameters, allowed):
    if set(parameters) - allowed:
        raise ValueError("Unknown change parameter")


def build_plan(req: ChangeRequest) -> dict:
    p, kind = req.parameters, req.change_type
    if req.device.device_type not in {"cisco_ios", "cisco_xe"}:
        raise ValueError("Provisioning is supported only for Cisco IOS/IOS-XE")
    if kind == "vlan":
        _exact_parameters(p, {"vlan_id", "name"})
        vlan = p.get("vlan_id")
        name = p.get("name")
        if type(vlan) is not int or not 1 <= vlan <= 4094 or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", name):
            raise ValueError("VLAN requires integer ID 1..4094 and a 1..32 character safe name")
        commands = [f"vlan {vlan}", f" name {name}"]
    elif kind == "interface":
        _exact_parameters(p, {"interface", "description", "shutdown"})
        iface = p.get("interface")
        description = p.get("description", "")
        shutdown = p.get("shutdown")
        if not isinstance(iface, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9/.:-]{0,63}", iface):
            raise ValueError("Invalid interface")
        if not isinstance(description, str) or not re.fullmatch(r"[ -~]{0,200}", description):
            raise ValueError("Description must be printable ASCII, at most 200 characters")
        if "shutdown" in p and type(shutdown) is not bool:
            raise ValueError("shutdown must be true or false")
        commands = [f"interface {iface}"]
        if description:
            commands.append(f" description {description}")
        if shutdown is not None:
            commands.append(" shutdown" if shutdown else " no shutdown")
        if len(commands) == 1:
            raise ValueError("No interface changes requested")
    elif kind == "static_route":
        _exact_parameters(p, {"prefix", "next_hop"})
        prefix = IPv4Network(p.get("prefix", ""), strict=True)
        next_hop = IPv4Address(p.get("next_hop", ""))
        if next_hop.is_multicast or next_hop.is_unspecified or next_hop.is_loopback or next_hop == IPv4Address("255.255.255.255"):
            raise ValueError("Use a valid IPv4 unicast next hop")
        commands = [f"ip route {prefix.network_address} {prefix.netmask} {next_hop}"]
    else:
        raise ValueError("Security policy provisioning is not implemented; use the migration review workflow")
    return {
        "change_id": str(uuid4()),
        "device": req.device.model_dump(),
        "change_type": kind,
        "commands": commands,
        "requested_by": req.requested_by,
        "status": "pending_approval",
        "execution": "not_started",
        "dry_run": True,
    }
