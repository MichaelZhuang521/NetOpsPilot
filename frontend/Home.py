import streamlit as st
import requests

st.set_page_config(page_title="NetOpsPilot",page_icon="🌐",layout="wide")
st.title("🌐 NetOpsPilot")
st.caption("Enterprise Network Automation & Migration Platform")
API=st.sidebar.text_input("API URL", "http://localhost:8000")
page=st.sidebar.radio("Module",["Overview","AWS Network Studio","CMDB 配置巡检","NetBox Inventory","Cisco Discovery","ASA → Palo Alto Migration","Configuration Provisioning"])
if page=="Overview":
    st.subheader("Automation control center")
    a,b,c=st.columns(3); a.metric("Core modules","6"); b.metric("Automation engine","Netmiko + Ansible"); c.metric("Write mode","Disabled by default")
    st.info("Start with sample configs and lab devices. Production changes require explicit approval and ALLOW_DEVICE_WRITES=true.")
    st.markdown("**Platform flow:** Inventory → Discovery → Analysis → Migration / Provisioning → Audit")
elif page=="AWS Network Studio":
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from app.aws_network.view import render as render_aws
    render_aws()
elif page=="CMDB 配置巡检":
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from pilot.view import render
    render()
elif page=="NetBox Inventory":
    import json
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from app.services.netbox_inventory import preview_inventory

    st.subheader("NetBox → Ansible inventory preview")
    st.caption("Offline only. Use synthetic or sanitized data. No NetBox or device connection is made.")
    site = st.text_input("NetBox site slug", "sydney")
    sample = (root / "examples/netbox/devices.json").read_text()
    raw = st.text_area("Complete device snapshot JSON", sample, height=300)
    if st.button("Build inventory preview"):
        try:
            if len(raw.encode("utf-8")) > 10_000_000:
                raise ValueError("Snapshot exceeds 10 MB preview limit")
            report = preview_inventory(json.loads(raw), site)
            st.metric("Eligible devices", report["included"])
            st.json(report["skipped"])
            st.json(report["inventory"])
            st.download_button("Download static Ansible inventory", json.dumps(report["inventory"], indent=2),
                               "netbox-inventory.json", "application/json")
        except ValueError as error:
            st.error(str(error))
elif page=="Cisco Discovery":
    st.subheader("Cisco device discovery")
    import json
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from app.services.analyzer import analyze_snapshot
    from app.services.report import render_html_report

    with st.expander("Offline demo · no network connection", expanded=True):
        demo_snapshot = json.loads((root / "examples/cisco/health_snapshot.json").read_text())
        st.caption("Synthetic IOS command output; inspect the health report without a live device.")
        if st.button("Analyze demo snapshot"):
            st.session_state["demo_health"] = analyze_snapshot(demo_snapshot)
        if "demo_health" in st.session_state:
            demo = st.session_state["demo_health"]
            a,b,c = st.columns(3)
            a.metric("CPU (5 sec)", f"{demo['cpu_5sec_percent']}%")
            b.metric("Parsed routes", demo["route_entries_estimate"])
            c.metric("Findings", len(demo["risks"]))
            st.dataframe(demo["interfaces"], hide_index=True)
            st.json(demo["risks"])
            st.download_button("Download demo HTML report", render_html_report([demo]),
                               "demo-health-report.html", "text/html")

    host=st.text_input("Device IP / hostname"); dtype=st.selectbox("Platform",["cisco_ios","cisco_xe","cisco_asa"])
    if st.button("Collect read-only snapshot"):
        try:
            r=requests.post(f"{API}/api/v1/discovery/collect",json={"devices":[{"host":host,"device_type":dtype}]},timeout=180); r.raise_for_status(); st.json(r.json())
        except Exception as e: st.error(str(e))
elif page=="ASA → Palo Alto Migration":
    st.subheader("Cisco ASA configuration migration")
    config=st.text_area("Paste sanitized ASA configuration",height=360,placeholder="object network ...")
    if st.button("Parse and generate PAN-OS candidate"):
        try:
            r=requests.post(f"{API}/api/v1/migration/asa-to-panos",json={"config":config},timeout=60); r.raise_for_status(); data=r.json()
            st.metric("ACL rules",data["summary"]["acl_rules"]); st.warning("Candidate only — not production ready. Review all findings.")
            st.subheader("Migration review"); st.json({"summary":data["summary"],"manual_review":data["manual_review"],"unsupported":data["intermediate_representation"]["unsupported"]})
            st.download_button("Download PAN-OS XML candidate",data["panos_candidate_xml"],file_name="panos_candidate.xml")
        except Exception as e: st.error(str(e))
else:
    st.subheader("Network change planner")
    kind=st.selectbox("Change type",["vlan","interface","static_route"])
    host=st.text_input("Target Cisco device")
    if kind=="vlan": params={"vlan_id":st.number_input("VLAN ID",1,4094,100),"name":st.text_input("VLAN name","USERS")}
    elif kind=="interface": params={"interface":st.text_input("Interface","GigabitEthernet1/0/1"),"description":st.text_input("Description","Managed by NetOpsPilot"),"shutdown":st.selectbox("Admin state",[False,True])}
    else: params={"prefix":st.text_input("Destination prefix","10.20.0.0/16"),"next_hop":st.text_input("Next hop","192.0.2.1")}
    if st.button("Generate dry-run plan"):
        try:
            r=requests.post(f"{API}/api/v1/provision/preview",json={"change_type":kind,"device":{"host":host},"parameters":params},timeout=30); r.raise_for_status(); st.session_state["plan"]=r.json(); st.session_state.pop("approval",None); st.json(st.session_state["plan"])
        except Exception as e: st.error(str(e))
    if "plan" in st.session_state:
        plan=st.session_state["plan"]
        approver=st.text_input("Approver identity")
        approval_secret=st.text_input("Approval secret (only required when live writes are enabled)",type="password")
        if st.button("Approve plan"):
            try:
                r=requests.post(f"{API}/api/v1/provision/{plan['change_id']}/approve",json={"approved_by":approver},headers={"X-Approval-Secret":approval_secret} if approval_secret else {},timeout=15); r.raise_for_status(); st.session_state["approval"]=r.json(); st.success("Approved. Execution still requires server-side write enablement.")
            except Exception as e: st.error(str(e))
        if "approval" in st.session_state:
            st.code(st.session_state["approval"]["approval_token"])
            st.caption("Execution API is intentionally gated; enable writes only in a lab and use a change window.")
