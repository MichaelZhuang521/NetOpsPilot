from typing import Literal
from pydantic import BaseModel, Field, IPvAnyAddress

class DeviceTarget(BaseModel):
    host: str
    device_type: str = "cisco_ios"
    name: str | None = None

class DiscoveryRequest(BaseModel):
    devices: list[DeviceTarget] = Field(min_length=1, max_length=50)

class MigrationRequest(BaseModel):
    config: str = Field(min_length=1)
    target_version: str = "PAN-OS 11.x"

class ChangeRequest(BaseModel):
    change_type: Literal["vlan", "interface", "static_route", "security_policy"]
    device: DeviceTarget
    parameters: dict
    requested_by: str = "operator"

class ApprovalRequest(BaseModel):
    approved_by: str = Field(min_length=2)
