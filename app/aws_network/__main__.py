"""Local-only Terraform workflow. No shell commands are accepted from the API."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .compiler import build
from .examples import EXAMPLES
from .model import NetworkSpec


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
        choices=["example", "preview", "export", "validate", "plan", "drift", "apply"],
    )
    p.add_argument("source", help="Example name or path to JSON specification")
    p.add_argument("--workdir")
    p.add_argument("--approve-sha256")
    args = p.parse_args()
    os.umask(0o077)
    spec = NetworkSpec.model_validate(
        EXAMPLES[args.source]
        if args.source in EXAMPLES
        else json.loads(Path(args.source).read_text())
    )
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
