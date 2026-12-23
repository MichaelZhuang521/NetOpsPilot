import json

import streamlit as st

from .catalog import inventory
from .compiler import build
from .examples import EXAMPLES
from .model import NetworkSpec
from .topology import topology, route_table, lookup, to_dot


def render():
    st.subheader("AWS Network Studio")
    st.caption("离线设计与导出 · 不需要 AWS 密钥 · 不会调用 AWS")
    profile = st.selectbox("Design", list(EXAMPLES))
    spec = NetworkSpec(**EXAMPLES[profile])
    col1, col2 = st.columns([1, 1.3])
    with col1:
        raw = st.text_area(
            "Network specification · JSON",
            json.dumps(spec.model_dump(), indent=2),
            height=520,
            key="network_" + profile,
        )
    with col2:
        try:
            spec = NetworkSpec.model_validate_json(raw)
            result = build(spec)
        except ValueError as error:
            st.error(str(error))
            return
        tf = result["terraform"]
        resources = tf["resource"]
        a, b, c = st.columns(3)
        a.metric("Resources", result["count"])
        b.metric("AZs", len(spec.zones))
        c.metric("Subnets", len(resources["aws_subnet"]))
        for warning in result["warnings"]:
            st.warning(warning)
        st.dataframe(
            [
                dict(Subnet=k, AZ=v["availability_zone"], CIDR=v["cidr_block"])
                for k, v in resources["aws_subnet"].items()
            ],
            hide_index=True,
        )
        st.download_button(
            "Download network.json",
            spec.model_dump_json(indent=2),
            "network.json",
            "application/json",
        )
        st.download_button(
            "Download main.tf.json",
            json.dumps(tf, indent=2),
            "main.tf.json",
            "application/json",
        )
    st.caption("Configuration SHA-256 · " + result["sha256"])
    with st.expander("Routes"):
        st.json(resources["aws_route"])
    with st.expander("Terraform"):
        st.json(tf)
    st.subheader("Network topology · 设计拓扑")
    graph = topology(spec)
    st.caption("Terraform 资源依赖关系，不代表实际网络流量路径。")
    with st.expander("Dependency graph"):
        show_all = st.checkbox("Show all resource types", key="aws_topology_all")
        st.graphviz_chart(to_dot(graph, network_only=not show_all))
        st.download_button("Download topology JSON", json.dumps(graph, indent=2),
                           "topology.json", "application/json")
        st.download_button("Download Graphviz DOT", to_dot(graph, network_only=False),
                           "topology.dot", "text/vnd.graphviz")
    with st.expander("Route diagnostics · 路由诊断"):
        st.caption("仅分析生成的 VPC 路由表；不验证安全策略或端到端连通性。")
        st.dataframe(route_table(spec), hide_index=True)
        source = st.selectbox("Source subnet", list(resources["aws_subnet"]), key="aws_route_source")
        destination = st.text_input("Destination IP", "10.1.1.53", key="aws_route_dest")
        if destination:
            try:
                st.json(lookup(spec, source, destination))
            except ValueError as error:
                st.warning(str(error))
    if spec.transit_policy == "explicit_vpn":
        with st.expander("Transit Gateway route policy · TGW 路由策略"):
            st.caption("Separate ingress tables; workload-side prefix and blackhole policy only. No live BGP or packet verification.")
            for resource_type in (
                "aws_ec2_transit_gateway_route_table_association",
                "aws_ec2_transit_gateway_route_table_propagation",
                "aws_ec2_transit_gateway_route",
            ):
                st.markdown(f"**{resource_type}**")
                st.json(resources[resource_type])
    st.subheader("Resource explorer · 资源定位")
    rows = inventory(spec)
    query = (
        st.text_input(
            "筛选资源地址或模块路径",
            key="aws_filter",
            placeholder="aws_route · vpn.py · nat_gateway",
        )
        .strip()
        .lower()
    )
    matches = [
        r
        for r in rows
        if any(query in r[k].lower() for k in ("address", "source", "requested_by"))
    ]
    st.caption(f"{len(matches)} / {len(rows)} 个配置实例 · 点击链接查看 GitHub 源码")
    if matches:
        st.dataframe(
            matches,
            hide_index=True,
            column_order=["address", "source", "code", "requested_by", "feature"],
            column_config={
                "code": st.column_config.LinkColumn("定义", display_text="源码"),
                "feature": st.column_config.LinkColumn("触发位置", display_text="源码"),
            },
        )
        address = st.selectbox(
            "查看单个 Terraform 配置块", [r["address"] for r in matches]
        )
        kind, key = address.split(".", 1)
        st.json(resources[kind][key])
        st.download_button(
            "Download filtered inventory",
            json.dumps(matches, indent=2),
            "resources.json",
            "application/json",
        )
    else:
        st.info("当前方案没有匹配项，请更换关键词或切换 Design。")
