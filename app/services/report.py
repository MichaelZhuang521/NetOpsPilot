from datetime import datetime, timezone
from html import escape

def value(v):
    return escape("N/A" if v is None else str(v))


def render_html_report(analyses: list[dict]) -> str:
    rows=[]
    for a in analyses:
        risk_html="".join(f"<li><b>{escape(r['severity'])}</b>: {escape(r['finding'])}</li>" for r in a.get('risks',[])) or "<li>No threshold-based findings</li>"
        iface_html="".join(f"<tr><td>{escape(i['interface'])}</td><td>{escape(i['admin_oper'])}</td><td>{escape(i['line_protocol'])}</td><td>{value(i.get('input_utilization_percent'))}</td><td>{value(i.get('output_utilization_percent'))}</td><td>{value(i.get('crc_errors'))}</td></tr>" for i in a.get('interfaces',[]))
        rows.append(f"<section><h2>{escape(str(a.get('device')))} ({escape(str(a.get('host')))})</h2><p>CPU (5 sec): {value(a.get('cpu_5sec_percent'))}% | Parsed routes: {value(a.get('route_entries_estimate'))} | Neighbors: {value(a.get('neighbor_entries_estimate'))} | ARP: {value(a.get('arp_entries_estimate'))}</p><h3>Findings</h3><ul>{risk_html}</ul><h3>Interfaces</h3><table><tr><th>Interface</th><th>State</th><th>Protocol</th><th>Input utilization (%)</th><th>Output utilization (%)</th><th>CRC errors</th></tr>{iface_html}</table></section>")
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>NetOpsPilot Network Report</title><style>body{{font:15px Arial;max-width:1100px;margin:36px auto;color:#172033}}section{{border:1px solid #d9e0ea;border-radius:8px;padding:20px;margin:20px 0}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #d9e0ea;padding:8px;text-align:left}}th{{background:#eef2f7}}li{{margin:6px 0}}</style></head><body><h1>NetOpsPilot Network Health Report</h1><p>Generated {datetime.now(timezone.utc).isoformat()}</p>{''.join(rows)}</body></html>"""
