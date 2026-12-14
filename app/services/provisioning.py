from uuid import uuid4
from app.models.schemas import ChangeRequest

ALLOWED = {"vlan", "interface", "static_route", "security_policy"}

def build_plan(req: ChangeRequest) -> dict:
    p=req.parameters; kind=req.change_type
    if kind == "vlan":
        vlan=int(p.get("vlan_id",0)); name=str(p.get("name",""))
        if not 1 <= vlan <= 4094 or not name or any(c in name for c in "\n\r"):
            raise ValueError("VLAN requires vlan_id 1..4094 and a safe name")
        commands=[f"vlan {vlan}",f" name {name}"]
    elif kind == "interface":
        iface=str(p.get("interface","")); description=str(p.get("description",""))
        if not iface or not all(c.isalnum() or c in "/.-" for c in iface): raise ValueError("Invalid interface")
        commands=[f"interface {iface}"]
        if description: commands.append(f" description {description}")
        if p.get("shutdown") is True: commands.append(" shutdown")
        elif p.get("shutdown") is False: commands.append(" no shutdown")
    elif kind == "static_route":
        prefix=str(p.get("prefix","")); next_hop=str(p.get("next_hop",""))
        import ipaddress
        prefix=str(ipaddress.ip_network(prefix,strict=False)); next_hop=str(ipaddress.ip_address(next_hop))
        commands=[f"ip route {prefix} {next_hop}"]
    else:
        raise ValueError("Security policy provisioning is intentionally preview-only in this starter; use PAN-OS API adapter after policy schema validation")
    return {"change_id":str(uuid4()),"device":req.device.model_dump(),"change_type":kind,
            "commands":commands,"requested_by":req.requested_by,"status":"pending_approval",
            "execution":"not_started","dry_run":True}
