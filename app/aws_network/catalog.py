"""Trace generated addresses to their definition and requesting feature."""

import sys
from collections import defaultdict

from .compiler import build
from .examples import EXAMPLES
from .model import NetworkSpec

BASE = "https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/"


def location(frame):
    name = frame.f_globals["__name__"]
    prefix = __package__ + "."
    if not name.startswith(prefix):
        raise RuntimeError("Unexpected external resource writer")
    return name[len(prefix) :].replace(".", "/") + ".py#L" + str(frame.f_lineno)


def inventory(spec):
    rows = []

    def record(kind, key):
        # The caller of add() owns the Terraform block. Shared writers have
        # a second location that explains which feature requested it.
        writer = sys._getframe(2)
        source = location(writer)
        request = (
            location(writer.f_back)
            if writer.f_code.co_name in ("sg", "route")
            else source
        )
        rows.append(
            dict(
                address=kind + "." + key,
                type=kind,
                source=source,
                requested_by=request,
                code=BASE + source,
                feature=BASE + request,
            )
        )

    build(spec, trace=record)
    return sorted(rows, key=lambda r: r["address"])


def catalog():
    groups = defaultdict(lambda: dict(sources=set(), profiles={}))
    for profile, values in EXAMPLES.items():
        for item in inventory(NetworkSpec(**values)):
            group = groups[item["type"]]
            group["sources"].add(item["source"])
            counts = group["profiles"]
            counts[profile] = counts.get(profile, 0) + 1
    return [
        dict(type=k, sources=sorted(g["sources"]), profiles=g["profiles"])
        for k, g in sorted(groups.items())
    ]


def markdown():
    lines = [
        "# AWS resource index",
        "",
        "Generated from all bundled designs. Each number counts generated instances. A zero means the example skips this type. Source links follow main. For a specific route or security group, use the Studio filter or run `python -m app.aws_network inventory hybrid` to find the requesting feature.",
        "",
        "| Terraform type | Definition | " + " | ".join(EXAMPLES) + " |",
        "|---|---|" + "---:|" * len(EXAMPLES),
    ]
    for row in catalog():
        links = ", ".join(f"[{s}]({BASE}{s})" for s in row["sources"])
        lines.append(
            "| "
            + row["type"]
            + " | "
            + links
            + " | "
            + " | ".join(str(row["profiles"].get(k, 0)) for k in EXAMPLES)
            + " |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(markdown(), end="")
