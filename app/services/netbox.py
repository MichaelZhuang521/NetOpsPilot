from app.core.config import settings

def sync_device_to_netbox(device: dict) -> dict:
    """Optional inventory upsert. Requires a pre-created device type, role and site in NetBox."""
    if not settings.netbox_url or not settings.netbox_token:
        return {"synced": False, "reason": "NETBOX_URL / NETBOX_TOKEN not configured"}
    import pynetbox
    nb=pynetbox.api(settings.netbox_url, token=settings.netbox_token)
    matches=nb.dcim.devices.filter(name=device.get("name", device["host"]))
    existing=next(iter(matches), None)
    if not existing:
        return {"synced":False,"reason":"Device not found; create device type, role and site then map IDs before enabling auto-create"}
    existing.comments=f"Last discovered by NetOpsPilot ({device['host']})"
    existing.save()
    return {"synced":True,"device_id":existing.id}
