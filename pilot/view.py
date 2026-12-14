import os
import uuid
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from pilot.audit import Archive, PROFILES, devices, fetch


def render():
    url = os.getenv("CMDB_URL")
    root = Path(os.getenv("AUDIT_DIR", ".audit")) / ("live" if url else "demo")
    archive = Archive(root)
    st.caption("NETOPSPILOT   /   CONFIGURATION AUDIT")
    st.title("配置巡检")
    if not url:
        st.info("演示模式 · 使用模拟设备，重复采集可查看差异。未连接真实网络。")
        inventory = {
            i: (f"192.0.2.{i}", kind)
            for i, kind in enumerate(
                ["cisco_ios", "juniper_junos", "paloalto_panos", "fortinet"], 1
            )
        }
    else:
        try:
            inventory = devices(url)
        except Exception:
            inventory = {}
            st.error("无法加载 CMDB，请检查连接和 devices 视图。仍可查看历史。")

    def label(key):
        host, kind = inventory[key]
        return f"{key} · {host} · {kind}"

    with st.expander("设备与巡检脚本"):
        st.dataframe(
            [
                {"设备": label(k), "只读命令": PROFILES.get(v[1], "暂不支持")}
                for k, v in inventory.items()
            ],
            hide_index=True,
        )
    choices = [k for k, v in inventory.items() if v[1] in PROFILES]
    selected = st.multiselect(
        "选择目标设备", choices, default=[] if url else choices, format_func=label
    )
    if st.button("下发采集任务", type="primary", disabled=not selected):
        batch = uuid.uuid4().hex
        progress = st.progress(0)
        for index, key in enumerate(selected):
            host, kind = inventory[key]
            progress.progress(index / len(selected), text=f"正在采集 {label(key)}")

            def reader():
                if url:
                    return fetch(url, key, host, kind)
                revision = 1 + sum(
                    r["device"] == str(key) and bool(r["snapshot"])
                    for r in archive.history()
                )
                return f"hostname lab-{key}\ninterface demo\n  description revision-{revision}\n"

            status = archive.run(batch, key, host, kind, reader)
            st.write(label(key) + "  ·  " + status)
            progress.progress(
                (index + 1) / len(selected), text=f"已完成 {index+1} / {len(selected)}"
            )
    rows = archive.history()
    st.subheader("采集记录")
    if not rows:
        st.caption("首次采集将建立配置基线。")
        st.stop()
    batches = list(dict.fromkeys(r["batch"] for r in rows))
    batch = st.selectbox("任务批次", batches, format_func=lambda x: x[:12])
    items = [r for r in rows if r["batch"] == batch]
    for col, title, count in zip(
        st.columns(4),
        ["已完成", "采集成功", "失败", "配置变更"],
        [
            len(items),
            sum(bool(r["snapshot"]) for r in items),
            sum(not r["snapshot"] for r in items),
            sum(r["status"] == "有变更" for r in items),
        ],
    ):
        col.metric(title, count)
    st.dataframe(
        [
            {
                "时间 (UTC)": r["created"],
                "设备": r["device"],
                "地址": r["host"],
                "类型": r["kind"],
                "结果": r["status"],
            }
            for r in items
        ],
        hide_index=True,
    )
    st.subheader("配置差异")
    reports = [r for r in items if r["diff"]]
    if reports:
        index = st.selectbox(
            "查看报告",
            range(len(reports)),
            format_func=lambda i: f"{reports[i]['device']} · {reports[i]['host']} · {reports[i]['status']}",
        )
        page = (root / reports[index]["diff"]).read_text(encoding="utf8")
        components.html(page, height=340, scrolling=True)
        st.download_button("下载 HTML 报告", page, "diff.html", "text/html")
    else:
        st.caption("暂无可比较的两次成功采集。")
