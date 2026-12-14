"""Conservative ASA subset parser. Generates a reviewable PAN-OS candidate, not a production-ready migration."""
import ipaddress, re, xml.etree.ElementTree as ET

def _network(value: str) -> str:
    value = value.strip()
    if value.lower() in {"any", "any4", "0.0.0.0/0"}: return "any"
    try: return str(ipaddress.ip_network(value, strict=False))
    except ValueError: return value

def parse_asa(config: str) -> dict:
    objects, services, acls, nats, interfaces, unsupported = {}, {}, [], [], [], []
    current = None
    for raw in config.splitlines():
        line = raw.strip()
        if not line or line.startswith("!") or line.startswith(":"): continue
        m = re.match(r"object network (\S+)", line, re.I)
        if m: current = ("network", m.group(1)); objects[m.group(1)] = {"name":m.group(1)}; continue
        m = re.match(r"object service (\S+)", line, re.I)
        if m: current = ("service", m.group(1)); services[m.group(1)] = {"name":m.group(1)}; continue
        m = re.match(r"access-list (\S+) extended (permit|deny) (tcp|udp|ip) (\S+) (\S+)(?: (?:eq) (\S+))?", line, re.I)
        if m:
            acls.append({"acl":m.group(1),"action":m.group(2).lower(),"protocol":m.group(3).lower(),
                         "source":m.group(4),"destination":m.group(5),"port":m.group(6)}); current=None; continue
        m = re.match(r"interface (\S+)", line, re.I)
        if m: current=("interface",m.group(1)); interfaces.append({"name":m.group(1)}); continue
        if line.startswith("nat "):
            nats.append(line); current=None; continue
        if current and current[0] == "network":
            obj = objects[current[1]]
            m = re.match(r"host (\S+)", line, re.I)
            if m: obj.update({"kind":"host", "value":m.group(1)}); continue
            m = re.match(r"subnet (\S+) (\S+)", line, re.I)
            if m:
                try: obj.update({"kind":"subnet", "value":str(ipaddress.IPv4Network((m.group(1),m.group(2)), strict=False))})
                except ValueError: unsupported.append(line)
                continue
            m = re.match(r"fqdn (?:v4|v6)?\s*(\S+)", line, re.I)
            if m: obj.update({"kind":"fqdn", "value":m.group(1)}); continue
            if line.startswith("nat ("): nats.append(line); continue
            if line.startswith("description "): obj["description"] = line[12:]; continue
            unsupported.append(line); continue
        if current and current[0] == "service":
            m = re.match(r"service (tcp|udp) destination eq (\d+)", line, re.I)
            if m: services[current[1]].update({"protocol":m.group(1).lower(),"destination_port":int(m.group(2))}); continue
            unsupported.append(line); continue
        m = re.match(r"access-list (\S+) extended (permit|deny) (tcp|udp|ip) (\S+) (\S+)(?: (?:eq) (\S+))?", line, re.I)
        if m:
            acls.append({"acl":m.group(1),"action":m.group(2).lower(),"protocol":m.group(3).lower(),
                         "source":m.group(4),"destination":m.group(5),"port":m.group(6)}); continue
        m = re.match(r"interface (\S+)", line, re.I)
        if m: current=("interface",m.group(1)); interfaces.append({"name":m.group(1)}); continue
        if current and current[0] == "interface":
            iface=interfaces[-1]
            m=re.match(r"nameif (\S+)",line,re.I)
            if m: iface["zone_candidate"]=m.group(1); continue
            m=re.match(r"ip address (\S+) (\S+)",line,re.I)
            if m: iface["ip_address"]=m.group(1); iface["netmask"]=m.group(2); continue
            if line.startswith("security-level "): iface["security_level"]=line.split()[-1]; continue
            unsupported.append(line); continue
        if line.startswith(("access-list ","nat ","object-group ","crypto ","tunnel-group ","route ","policy-map ","class-map ")):
            unsupported.append(line)
    return {"network_objects":objects,"service_objects":services,"acls":acls,"nat_statements":nats,
            "interfaces":interfaces,"unsupported":sorted(set(unsupported))}

def generate_panos_candidate(ir: dict) -> str:
    root=ET.Element("config"); devices=ET.SubElement(root,"devices"); entry=ET.SubElement(devices,"entry",{"name":"localhost.localdomain"})
    vsys=ET.SubElement(ET.SubElement(entry,"vsys"),"entry",{"name":"vsys1"})
    addr=ET.SubElement(vsys,"address")
    for name,obj in ir["network_objects"].items():
        if obj.get("kind") not in {"host","subnet","fqdn"}: continue
        e=ET.SubElement(addr,"entry",{"name":name}); ET.SubElement(e,obj["kind"]).text=obj["value"]
        if obj.get("description"): ET.SubElement(e,"description").text=obj["description"]
    services=ET.SubElement(vsys,"service")
    for name,obj in ir["service_objects"].items():
        if "protocol" not in obj: continue
        e=ET.SubElement(services,"entry",{"name":name}); proto=ET.SubElement(e,obj["protocol"]); ET.SubElement(proto,"port").text=str(obj["destination_port"])
    rules=ET.SubElement(ET.SubElement(vsys,"rulebase"),"security"); rules=ET.SubElement(rules,"rules")
    for i,acl in enumerate(ir["acls"],1):
        # Candidate uses object names as address references; raw IP literals are retained as names for manual correction.
        e=ET.SubElement(rules,"entry",{"name":f"asa-{acl['acl']}-{i}"})
        ET.SubElement(e,"from").append(ET.Element("member")); e.find("from/member").text="any"
        ET.SubElement(e,"to").append(ET.Element("member")); e.find("to/member").text="any"
        for tag,val in (("source",acl["source"]),("destination",acl["destination"])):
            parent=ET.SubElement(e,tag); ET.SubElement(parent,"member").text=val
        ET.SubElement(e,"application").append(ET.Element("member")); e.find("application/member").text="any"
        ET.SubElement(e,"service").append(ET.Element("member")); e.find("service/member").text="application-default"
        ET.SubElement(e,"action").text="allow" if acl["action"]=="permit" else "deny"
        ET.SubElement(e,"description").text=f"Generated from ASA ACL {acl['acl']} - REVIEW REQUIRED"
    return ET.tostring(root,encoding="unicode")

def migrate_asa(config: str) -> dict:
    ir=parse_asa(config); xml=generate_panos_candidate(ir)
    manual=[]
    if ir["acls"]: manual.append("Validate zones, rule ordering, service/application mapping and address object references.")
    if ir["nat_statements"]: manual.append("NAT statements were detected but are not translated; create and validate PAN-OS NAT rules manually.")
    if ir["interfaces"]: manual.append("Interface IPs and nameifs are extracted as metadata only; map virtual routers, zones and interfaces manually.")
    if ir["unsupported"]: manual.append("Unsupported ASA syntax requires manual design and conversion.")
    return {"intermediate_representation":ir,"panos_candidate_xml":xml,"manual_review":manual,
            "summary":{"network_objects":len(ir["network_objects"]),"service_objects":len(ir["service_objects"]),
                       "acl_rules":len(ir["acls"]),"nat_statements_detected":len(ir["nat_statements"]),
                       "unsupported_lines":len(ir["unsupported"])},"production_ready":False}
