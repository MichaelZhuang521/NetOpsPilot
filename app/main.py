from app.aws_network.catalog import catalog, inventory
from app.aws_network.compiler import build as build_aws_network
from app.aws_network.model import NetworkSpec
from app.aws_network.examples import EXAMPLES
from app.aws_network.topology import topology, route_table, lookup
from fastapi import FastAPI, HTTPException, Header
from secrets import compare_digest, token_urlsafe
from threading import Lock
from app.models.schemas import DiscoveryRequest, MigrationRequest, ChangeRequest, ApprovalRequest
from app.services.device import collect_device, send_config
from app.services.analyzer import analyze_snapshot
from app.services.migration import migrate_asa
from app.services.provisioning import build_plan
from app.services.report import render_html_report
from app.core.config import settings

app=FastAPI(title="NetOpsPilot API",version="0.1.0",description="Lab-first network discovery, firewall migration and provisioning")
CHANGES={}
CHANGE_LOCK=Lock()
APPROVAL_TOKENS={}

def require_write_secret(secret):
    if not settings.allow_device_writes:
        return
    configured = settings.approval_secret
    if len(configured) < 32 or configured in {'change-me', 'replace-with-a-long-random-secret'}:
        raise HTTPException(403, 'Configure a strong APPROVAL_SECRET before enabling writes')
    if not secret or not compare_digest(secret.encode(), configured.encode()):
        raise HTTPException(403, 'Valid X-Approval-Secret required')

@app.get("/health")
def health(): return {"status":"ok","writes_enabled":settings.allow_device_writes}

@app.post("/api/v1/discovery/collect")
def discovery(req: DiscoveryRequest):
    results=[]
    for device in req.devices:
        try:
            snapshot=collect_device(device.host,device.device_type,device.name)
            results.append({"snapshot":snapshot,"analysis":analyze_snapshot(snapshot)})
        except Exception as exc:
            results.append({"device":device.host,"error":str(exc)})
    return {"count":len(results),"results":results}

@app.post("/api/v1/discovery/report")
def discovery_report(payload: dict):
    analyses=payload.get("analyses", [])
    if not isinstance(analyses, list): raise HTTPException(422, "analyses must be a list")
    return {"html": render_html_report(analyses)}

@app.post("/api/v1/migration/asa-to-panos")
def migration(req: MigrationRequest):
    try: return migrate_asa(req.config)
    except Exception as exc: raise HTTPException(400,str(exc))

@app.post("/api/v1/provision/preview")
def preview(req: ChangeRequest):
    try:
        plan = build_plan(req)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    with CHANGE_LOCK:
        CHANGES[plan["change_id"]] = plan
        return dict(plan)


@app.post("/api/v1/provision/{change_id}/approve")
def approve(change_id: str, req: ApprovalRequest, x_approval_secret: str | None = Header(default=None)):
    require_write_secret(x_approval_secret)
    with CHANGE_LOCK:
        plan = CHANGES.get(change_id)
        if not plan:
            raise HTTPException(404, "Change not found")
        if plan["status"] != "pending_approval":
            raise HTTPException(409, "Change already reviewed or executed")
        plan.update(status="approved", approved_by=req.approved_by)
        token = token_urlsafe(32)
        APPROVAL_TOKENS[change_id] = token
        return {"change_id": change_id, "status": "approved", "approval_token": token}


@app.post("/api/v1/provision/{change_id}/execute")
def execute(change_id: str, approval_token: str, x_approval_secret: str | None = Header(default=None)):
    if not settings.allow_device_writes:
        raise HTTPException(403, "Device writes are disabled")
    require_write_secret(x_approval_secret)
    with CHANGE_LOCK:
        plan = CHANGES.get(change_id)
        if not plan:
            raise HTTPException(404, "Change not found")
        token = APPROVAL_TOKENS.get(change_id)
        if plan["status"] != "approved" or not token or not compare_digest(approval_token.encode(), token.encode()):
            raise HTTPException(403, "Valid unused approval required")
        # Claim and invalidate before network IO so concurrent requests cannot repeat the write.
        APPROVAL_TOKENS.pop(change_id)
        plan.update(status="executing", execution="in_progress", dry_run=False)
    try:
        result = send_config(plan["device"]["host"], plan["device"]["device_type"], plan["commands"])
    except Exception as exc:
        with CHANGE_LOCK:
            plan.update(status="failed", execution="failed")
        raise HTTPException(502, "Device execution failed; inspect device state before planning again") from exc
    with CHANGE_LOCK:
        plan.update(status="executed", execution="completed", device_response=result)
        return dict(plan)


@app.get("/api/v1/aws/examples")
def aws_examples():
    return {name: NetworkSpec(**spec).model_dump() for name, spec in EXAMPLES.items()}


@app.post("/api/v1/aws/preview")
def aws_preview(spec: NetworkSpec):
    return build_aws_network(spec)


@app.get("/api/v1/aws/catalog")
def aws_catalog():
    return catalog()


@app.post("/api/v1/aws/inventory")
def aws_inventory(spec: NetworkSpec):
    return inventory(spec)


@app.post("/api/v1/aws/topology")
def aws_topology(spec: NetworkSpec):
    return topology(spec)


@app.post("/api/v1/aws/routes")
def aws_routes(spec: NetworkSpec):
    return route_table(spec)


@app.post("/api/v1/aws/route-lookup")
def aws_route_lookup(spec: NetworkSpec, subnet: str, destination: str):
    try:
        return lookup(spec, subnet, destination)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
