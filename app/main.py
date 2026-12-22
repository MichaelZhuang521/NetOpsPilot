from app.aws_network.catalog import catalog, inventory
from app.aws_network.compiler import build as build_aws_network
from app.aws_network.model import NetworkSpec
from app.aws_network.examples import EXAMPLES
from fastapi import FastAPI, HTTPException
from app.models.schemas import DiscoveryRequest, MigrationRequest, ChangeRequest, ApprovalRequest
from app.services.device import collect_device, send_config
from app.services.analyzer import analyze_snapshot
from app.services.migration import migrate_asa
from app.services.provisioning import build_plan
from app.services.report import render_html_report
from app.core.config import settings

app=FastAPI(title="NetOpsPilot API",version="0.1.0",description="Lab-first network discovery, firewall migration and provisioning")
CHANGES={}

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
    try: plan=build_plan(req)
    except Exception as exc: raise HTTPException(422,str(exc))
    CHANGES[plan["change_id"]]=plan
    return plan

@app.post("/api/v1/provision/{change_id}/approve")
def approve(change_id: str, req: ApprovalRequest):
    plan=CHANGES.get(change_id)
    if not plan: raise HTTPException(404,"Change not found")
    plan["status"]="approved"; plan["approved_by"]=req.approved_by; plan["approval_token"]=f"approved:{change_id}:{req.approved_by}"
    return {"change_id":change_id,"status":"approved","approval_token":plan["approval_token"]}

@app.post("/api/v1/provision/{change_id}/execute")
def execute(change_id: str, approval_token: str):
    plan=CHANGES.get(change_id)
    if not plan: raise HTTPException(404,"Change not found")
    if plan.get("status")!="approved" or approval_token != plan.get("approval_token"):
        raise HTTPException(403,"Valid approval required")
    if not settings.allow_device_writes: raise HTTPException(403,"Device writes are disabled")
    try:
        result=send_config(plan["device"]["host"],plan["device"]["device_type"],plan["commands"])
        plan.update({"status":"executed","execution":"completed","device_response":result})
        return plan
    except Exception as exc:
        plan.update({"status":"failed","execution":"failed","error":str(exc)})
        raise HTTPException(502,str(exc))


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
