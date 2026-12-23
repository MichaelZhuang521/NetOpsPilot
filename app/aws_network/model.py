"""Closed input schema. Never interpolate user-provided Terraform expressions."""

from ipaddress import IPv4Address, IPv4Network
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Account = Annotated[str, Field(pattern=r"^\d{12}$")]
VpcId = Annotated[str, Field(pattern=r"^vpc-[a-f0-9]{8}([a-f0-9]{9})?$")]
Network = Annotated[str, Field(max_length=18, pattern=r"^[0-9./]+$")]
Host = Annotated[str, Field(max_length=15, pattern=r"^[0-9.]+$")]
Domain = Annotated[
    str, Field(max_length=128, pattern=r"^[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)+$")
]


class Peer(Strict):
    vpc: VpcId
    cidr: Network


class VPN(Strict):
    customer_ip: Host
    customer_asn: int = Field(ge=1, le=65534)
    remote: Network


class Forward(Strict):
    domain: Domain
    servers: list[Host] = Field(min_length=1, max_length=4)


Certificate = Annotated[
    str,
    Field(
        pattern=r"^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$"
    ),
]


class RemoteAccess(Strict):
    certificate: Certificate
    root_certificate: Certificate
    cidr: Network


class NetworkSpec(Strict):
    certificate: Certificate | None = None
    accelerator: bool = False
    client_vpn: RemoteAccess | None = None
    cdn_origin: Domain | None = None
    lattice: bool = False
    core_network: (
        Annotated[str, Field(pattern="^core-network-[a-f0-9]{17}$")] | None
    ) = None
    name: str = Field(default="pilot", pattern=r"^[a-z][a-z0-9]{2,15}$")
    account: Account
    region: str = Field(
        default="ap-southeast-2", pattern=r"^(ap|us|eu|ca|sa|af|me|il|mx)-[a-z]+-\d$"
    )
    cidr: Network = "10.50.0.0/16"
    zones: list[Annotated[str, Field(pattern="^[a-z]$")]] = Field(
        default=["a", "b"], min_length=2, max_length=3
    )
    nat: Literal["none", "single", "per_az"] = "none"
    ipv6: bool = False
    isolated_acl: bool = False
    gateway: list[Literal["s3", "dynamodb"]] = Field(default=["s3"], max_length=2)
    interfaces: list[
        Literal[
            "ssm",
            "ssmmessages",
            "ec2",
            "logs",
            "kms",
            "sts",
            "secretsmanager",
            "ecr.api",
            "ecr.dkr",
        ]
    ] = Field(default=[], max_length=9)
    endpoints_service: bool = False
    transit: bool = False
    transit_policy: Literal["default", "explicit_vpn"] = "default"
    transit_blackholes: list[Network] = Field(default=[], max_length=16)
    share_with: Account | None = None
    peer: Peer | None = None
    vpn: VPN | None = None
    dx_gateway: (
        Annotated[str, Field(pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]
        | None
    ) = None
    private_zone: Domain | None = None
    inbound_dns: bool = False
    forward: Forward | None = None
    balancer: Literal["none", "alb", "nlb"] = "none"
    targets: list[Host] = Field(default=[], max_length=32)
    waf: bool = False
    flow_logs: bool = False
    mirror_ipam: bool = False
    firewall: bool = False

    @model_validator(mode="after")
    def validate_design(self):
        net = IPv4Network(self.cidr)
        if not 16 <= net.prefixlen <= 20 or not any(
            net.subnet_of(IPv4Network(c))
            for c in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
        ):
            raise ValueError("Use an aligned RFC1918 /16 through /20")
        for values in (self.zones, self.gateway, self.interfaces, self.targets):
            if len(values) != len(set(values)):
                raise ValueError("Remove duplicate entries")
        if (self.share_with or self.vpn or self.dx_gateway) and not self.transit:
            raise ValueError("Enable transit first")
        if self.transit_policy == "explicit_vpn":
            if not self.transit or not self.vpn or self.share_with or self.dx_gateway or self.ipv6:
                raise ValueError("Explicit VPN transit policy requires IPv4 transit and VPN, without RAM sharing or Direct Connect")
            remote = IPv4Network(self.vpn.remote)
            blocks = [IPv4Network(prefix) for prefix in self.transit_blackholes]
            if any(block == remote or not block.subnet_of(remote) for block in blocks):
                raise ValueError("Each TGW blackhole must be a more-specific prefix inside the VPN remote network")
            for index, block in enumerate(blocks):
                if any(block.overlaps(other) for other in blocks[:index]):
                    raise ValueError("TGW blackhole prefixes must not overlap")
        elif self.transit_blackholes:
            raise ValueError("TGW blackholes require the explicit_vpn transit policy")
        if self.share_with == self.account:
            raise ValueError("Share with a different account")
        if self.firewall and (self.nat != "per_az" or self.ipv6):
            raise ValueError("Egress firewall requires per_az NAT and IPv4 only")
        if self.waf and self.balancer != "alb":
            raise ValueError("WAF requires ALB")
        if self.endpoints_service and self.balancer != "nlb":
            raise ValueError("Endpoint service requires NLB")
        if self.targets and self.balancer == "none":
            raise ValueError("Select a load balancer")
        if self.vpn and (
            (
                self.account != "000000000000"
                and not IPv4Address(self.vpn.customer_ip).is_global
            )
            or IPv4Address(self.vpn.customer_ip).is_multicast
            or self.vpn.customer_asn == 64512
        ):
            raise ValueError("Use public unicast customer gateway and distinct ASN")
        nets = [net]
        for prefix in ([self.peer.cidr] if self.peer else []) + (
            [self.vpn.remote] if self.vpn else []
        ):
            other = IPv4Network(prefix)
            if other.prefixlen == 0 or any(other.overlaps(n) for n in nets):
                raise ValueError("Overlapping or default remote route")
            nets.append(other)
        if self.forward:
            for ip in self.forward.servers:
                if not any(IPv4Address(ip) in n for n in nets):
                    raise ValueError("DNS server outside known routes")
        for ip in self.targets:
            addr = IPv4Address(ip)
            if not any(addr in self.subnet("app", z) for z in self.zones) or int(
                addr
            ) % 256 in [0, 1, 2, 3, 255]:
                raise ValueError("Target must be usable in an app subnet")
        if self.accelerator and not self.certificate:
            raise ValueError("Accelerator requires TLS")
        if self.certificate and self.balancer == "none":
            raise ValueError("TLS requires a load balancer")
        certificates = [self.certificate]
        if self.client_vpn:
            certificates.extend(
                [self.client_vpn.certificate, self.client_vpn.root_certificate]
            )
            remote = IPv4Network(self.client_vpn.cidr)
            if (
                not 12 <= remote.prefixlen <= 22
                or not remote.is_private
                or any(remote.overlaps(n) for n in nets)
            ):
                raise ValueError(
                    "Client range must be private, /12 to /22 and non-overlapping"
                )
        if any(
            c and not c.startswith(f"arn:aws:acm:{self.region}:{self.account}:")
            for c in certificates
        ):
            raise ValueError("Choose ACM certificates from this account and region")
        return self

    def subnet(self, tier, z):
        slot = ["edge", "app", "data", "inspect"].index(tier) * 4 + self.zones.index(z)
        return IPv4Network(
            (int(IPv4Network(self.cidr).network_address) + slot * 256, 24)
        )
