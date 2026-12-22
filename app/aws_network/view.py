import json

import streamlit as st

from .compiler import build
from .examples import EXAMPLES
from .model import NetworkSpec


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
