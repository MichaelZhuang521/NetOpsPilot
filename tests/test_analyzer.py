from app.services.analyzer import analyze_snapshot

def test_down_interface_detected():
    snap={'name':'sw1','host':'192.0.2.1','raw':{'show interfaces':'Gi1/0/1 is up, line protocol is up\nGi1/0/2 is down, line protocol is down'}}
    result=analyze_snapshot(snap)
    assert len(result['interfaces'])==2
    assert result['risks'][0]['severity']=='warning'


def test_ios_telemetry_and_known_limitations():
    snap = {"name":"lab","raw":{
      "show interfaces":"""GigabitEthernet1/0/1 is up, line protocol is up (connected)
  MTU 1500 bytes, BW 100000 Kbit/sec
  5 minute input rate 90000000 bits/sec, 10 packets/sec
  5 minute output rate 10000000 bits/sec, 1 packets/sec
  12 input errors, 3 CRC, 0 frame
  0 output errors
GigabitEthernet1/0/2 is administratively down, line protocol is down
  MTU 1500 bytes, BW 1000000 Kbit/sec""",
      "show processes cpu":"CPU utilization for five seconds: 85%/10%; one minute: 40%; five minutes: 30%",
      "show ip route":"""Codes: C - connected, S - static
Gateway of last resort is 192.0.2.1
C    10.0.0.0/24 is directly connected, Gi1/0/1
S*   0.0.0.0/0 [1/0] via 192.0.2.1
                [1/0] via 192.0.2.2
O IA 10.20.0.0/16 [110/2] via 192.0.2.2""",
      "show cdp neighbors detail":"Device ID: sw2\nDevice ID: sw3",
      "show ip arp":"Protocol Address Age Hardware Addr Type Interface\nInternet 192.0.2.1 2 aa.bb.cc ARPA Gi1/0/1",
    }}
    result=analyze_snapshot(snap)
    first, second=result["interfaces"]
    assert first["input_utilization_percent"]==90
    assert first["output_utilization_percent"]==10
    assert first["crc_errors"]==3 and second["input_utilization_percent"] is None
    assert result["cpu_5sec_percent"]==85 and result["cpu_1min_percent"]==40
    assert result["route_entries_estimate"]==3
    assert result["neighbor_entries_estimate"]==2 and result["arp_entries_estimate"]==1
    assert not any("unexpectedly down" in r["finding"] for r in result["risks"])
    assert len(result["risks"])==3
    from app.services.report import render_html_report
    html=render_html_report([result])
    assert "Input utilization (%)" in html and "90.0" in html and "N/A" in html


def test_offline_cisco_demo_ui():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    ui=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"frontend/Home.py"), default_timeout=30).run()
    ui.sidebar.radio[0].set_value("Cisco Discovery").run()
    next(b for b in ui.button if b.label=="Analyze demo snapshot").click().run()
    assert not ui.exception
    assert ui.metric[0].value=="83%"
    assert ui.metric[1].value=="3"
