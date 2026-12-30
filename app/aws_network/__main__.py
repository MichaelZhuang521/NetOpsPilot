"""Local-only Terraform workflow. No shell commands are accepted from the API."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .catalog import catalog, inventory
from .compiler import build
from .discovery import compare, discover
from .config_review import review_configuration
from .route_review import review_routes
from .security_group_review import review_security_groups
from .tgw_review import review_tgw_policy
from .nacl_review import review_network_acls
from .import_review import review_imports, load_review_json
from .examples import EXAMPLES
from .model import NetworkSpec
from .topology import topology, route_table, lookup, to_dot


def command(folder, *args, capture=False):
    return subprocess.run(
        ["terraform", *args],
        cwd=folder,
        check=True,
        stdout=subprocess.PIPE if capture else sys.stderr,
    ).stdout


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lifecycle(mode, report, workdir, approval=None):
    folder = Path(workdir).resolve()
    if folder.exists() and not folder.is_dir():
        raise ValueError("Select a directory")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = folder / "main.tf.json"
    plan = folder / "change.tfplan"
    marker = folder / ".pilot-account"
    account = report["terraform"]["provider"]["aws"]["allowed_account_ids"][0]
    if any(p.is_symlink() for p in (marker, plan, config)):
        raise ValueError("Do not use symlinked inputs")
    if marker.exists():
        if marker.read_text() != account:
            raise ValueError("Different AWS account. Use a fresh directory")
    elif any(folder.iterdir()):
        raise ValueError("Start with an empty directory")
    else:
        marker.write_text(account)
    if any(p != config for p in [*folder.glob("*.tf"), *folder.glob("*.tf.json")]):
        raise ValueError("Use a dedicated Terraform directory")
    data = json.dumps(report["terraform"], sort_keys=True, indent=2).encode()
    if mode == "apply":
        if (
            not approval
            or not plan.is_file()
            or not config.is_file()
            or config.read_bytes() != data
            or digest(plan) != approval
        ):
            raise ValueError(
                "Saved plan, network definition or approved SHA-256 mismatch"
            )
        command(folder, "apply", "-input=false", plan.name)
        plan.unlink()
        return
    plan.unlink(missing_ok=True)
    config.write_bytes(data)
    command(folder, "init", "-input=false")
    command(folder, "validate")
    if mode == "validate":
        return
    args = ["plan", "-input=false", "-out=" + plan.name]
    if mode == "drift":
        args.append("-refresh-only")
    command(folder, *args)
    if mode == "drift":
        plan.unlink()
        return
    print(
        "Review the full plan before approving. SHA-256:", digest(plan), file=sys.stderr
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        choices=[
            "inventory",
            "topology",
            "routes",
            "route-lookup",
            "catalog",
            "compare",
            "discover",
            "import-review",
            "config-review",
            "route-review",
            "sg-review",
            "tgw-review",
            "nacl-review",
            "example",
            "preview",
            "export",
            "validate",
            "plan",
            "drift",
            "apply",
        ],
    )
    p.add_argument("--vpc-id")
    p.add_argument("--discovery", help="Local discovery snapshot JSON")
    p.add_argument("--nacl-snapshot", help="Local normalized network ACL snapshot JSON")
    p.add_argument("--tgw-snapshot", help="Local normalized IPv4 transit gateway snapshot JSON")
    p.add_argument("--sg-snapshot", help="Local normalized IPv4 security group snapshot JSON")
    p.add_argument("--route-snapshot", help="Local normalized IPv4 route table snapshot JSON")
    p.add_argument("--attributes", help="Local normalized VPC/subnet attribute snapshot JSON")
    p.add_argument("--mapping", help="Explicit address-to-ID mapping JSON")
    p.add_argument("--dot", action="store_true", help="Export topology as Graphviz DOT")
    p.add_argument("--subnet", help="Source subnet key for route lookup")
    p.add_argument("--destination", help="Destination IP for route lookup")
    p.add_argument("--state", help="Terraform show JSON file or - for stdin")
    p.add_argument(
        "source", nargs="?", help="Example name or path to JSON specification"
    )
    p.add_argument("--workdir")
    p.add_argument("--approve-sha256")
    args = p.parse_args()
    os.umask(0o077)
    if args.mode == "catalog":
        print(json.dumps(catalog(), indent=2))
        return
    if not args.source:
        p.error("Provide an example name or network.json")
    spec = NetworkSpec.model_validate(
        EXAMPLES[args.source]
        if args.source in EXAMPLES
        else json.loads(Path(args.source).read_text())
    )
    if args.mode == "discover":
        if not args.vpc_id:
            p.error("Supply --vpc-id")
        print(json.dumps(discover(spec, args.vpc_id), indent=2))
        return
    if args.mode == "nacl-review":
        if not args.discovery or not args.nacl_snapshot or not args.mapping:
            p.error("Supply --discovery, --nacl-snapshot and --mapping local JSON files")
        print(json.dumps(review_network_acls(
            spec, load_review_json(args.discovery), load_review_json(args.nacl_snapshot),
            load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "tgw-review":
        if not args.tgw_snapshot or not args.mapping:
            p.error("Supply --tgw-snapshot and --mapping local JSON files")
        print(json.dumps(review_tgw_policy(spec, load_review_json(args.tgw_snapshot),
                                           load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "sg-review":
        if not args.discovery or not args.sg_snapshot or not args.mapping:
            p.error("Supply --discovery, --sg-snapshot and --mapping local JSON files")
        print(json.dumps(review_security_groups(
            spec, load_review_json(args.discovery), load_review_json(args.sg_snapshot),
            load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "route-review":
        if not args.discovery or not args.route_snapshot or not args.mapping:
            p.error("Supply --discovery, --route-snapshot and --mapping local JSON files")
        print(json.dumps(review_routes(
            spec, load_review_json(args.discovery), load_review_json(args.route_snapshot),
            load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "config-review":
        if not args.discovery or not args.attributes or not args.mapping:
            p.error("Supply --discovery, --attributes and --mapping local JSON files")
        print(json.dumps(review_configuration(
            spec, load_review_json(args.discovery), load_review_json(args.attributes),
            load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "import-review":
        if not args.discovery or not args.state or not args.mapping:
            p.error("Supply --discovery, --state and --mapping local JSON files")
        print(json.dumps(review_imports(spec, load_review_json(args.discovery),
                                       load_review_json(args.state), load_review_json(args.mapping)), indent=2))
        return
    if args.mode == "topology":
        graph = topology(spec)
        print(to_dot(graph, network_only=False) if args.dot else json.dumps(graph, indent=2))
        return
    if args.mode == "routes":
        print(json.dumps(route_table(spec), indent=2))
        return
    if args.mode == "route-lookup":
        if not args.subnet or not args.destination:
            p.error("Supply --subnet and --destination")
        print(json.dumps(lookup(spec, args.subnet, args.destination), indent=2))
        return
    if args.mode == "inventory":
        print(json.dumps(inventory(spec), indent=2))
        return
    if args.mode == "compare":
        if not args.state:
            p.error("Supply --state PATH or --state -")
        snapshot = (
            json.load(sys.stdin)
            if args.state == "-"
            else json.loads(Path(args.state).read_text())
        )
        print(json.dumps(compare(spec, snapshot), indent=2))
        return
    report = build(spec)
    if args.mode in ("example", "preview", "export"):
        print(
            json.dumps(
                {
                    "example": spec.model_dump(),
                    "preview": report,
                    "export": report["terraform"],
                }[args.mode],
                indent=2,
            )
        )
        return
    if not args.workdir:
        p.error("Supply a dedicated --workdir outside the repository")
    if args.mode != "validate" and spec.account == "000000000000":
        p.error("Replace example identifiers before cloud operations")
    lifecycle(args.mode, report, args.workdir, args.approve_sha256)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
