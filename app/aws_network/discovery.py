"""Compare managed resource addresses from a local terraform show -json snapshot."""

from .catalog import inventory


def state_addresses(snapshot):
    if (
        not isinstance(snapshot, dict)
        or not str(snapshot.get("format_version", "")).startswith("1.")
        or "planned_values" in snapshot
    ):
        raise ValueError("Expected Terraform state JSON v1, not a plan")
    values = snapshot.get("values")
    if not isinstance(values, dict) or not isinstance(values.get("root_module"), dict):
        raise ValueError("Missing root module")

    def walk(module):
        for item in module.get("resources", []):
            if item.get("mode") == "managed" and item.get("type", "").startswith(
                "aws_"
            ):
                yield item["address"]
        for child in module.get("child_modules", []):
            yield from walk(child)

    return set(walk(values["root_module"]))


def compare(spec, snapshot):
    observed = state_addresses(snapshot)
    expected = {r["address"] for r in inventory(spec)}
    return {
        "only_in_design": sorted(expected - observed),
        "only_in_state": sorted(observed - expected),
        "in_both": sorted(expected & observed),
    }


# Only these EC2 operations are exposed. No caller-supplied method names.
READERS = {
    "aws_vpc": ("describe_vpcs", "Vpcs", "VpcId", "vpc-id"),
    "aws_subnet": ("describe_subnets", "Subnets", "SubnetId", "vpc-id"),
    "aws_route_table": (
        "describe_route_tables",
        "RouteTables",
        "RouteTableId",
        "vpc-id",
    ),
    "aws_network_acl": (
        "describe_network_acls",
        "NetworkAcls",
        "NetworkAclId",
        "vpc-id",
    ),
    "aws_security_group": (
        "describe_security_groups",
        "SecurityGroups",
        "GroupId",
        "vpc-id",
    ),
    "aws_internet_gateway": (
        "describe_internet_gateways",
        "InternetGateways",
        "InternetGatewayId",
        "attachment.vpc-id",
    ),
    "aws_nat_gateway": (
        "describe_nat_gateways",
        "NatGateways",
        "NatGatewayId",
        "vpc-id",
    ),
    "aws_vpc_endpoint": (
        "describe_vpc_endpoints",
        "VpcEndpoints",
        "VpcEndpointId",
        "vpc-id",
    ),
}


def discover(spec, vpc_id, session=None):
    """Local CLI only. Require explicit VPC, account and region. Return IDs only."""
    from pydantic import TypeAdapter

    from .model import VpcId

    TypeAdapter(VpcId).validate_python(vpc_id)
    if spec.account == "000000000000":
        raise ValueError("Replace the example account first")
    if session is None:
        try:
            import boto3
        except ImportError:
            raise ValueError("Install boto3 to enable read-only discovery") from None
        session = boto3.Session()
    identity = session.client("sts", region_name=spec.region).get_caller_identity()
    if identity["Account"] != spec.account:
        raise ValueError("AWS identity does not match the specification")
    ec2 = session.client("ec2", region_name=spec.region)
    results = {}
    for kind, (operation, key, field, scope) in READERS.items():
        filters = "Filter" if kind == "aws_nat_gateway" else "Filters"
        request = {filters: [dict(Name=scope, Values=[vpc_id])]}
        ids = set()
        while True:
            response = getattr(ec2, operation)(**request)
            for item in response[key]:
                if kind == "aws_vpc" and (
                    item["OwnerId"] != spec.account or item["VpcId"] != vpc_id
                ):
                    raise ValueError("VPC ownership mismatch")
                ids.add(item[field])
            if not response.get("NextToken"):
                break
            request["NextToken"] = response["NextToken"]
        if kind == "aws_vpc" and not ids:
            raise ValueError("No matching VPC")
        results[kind] = sorted(ids)
    return dict(account=spec.account, region=spec.region, vpc=vpc_id, resources=results)
