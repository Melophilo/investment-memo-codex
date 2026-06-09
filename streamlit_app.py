from __future__ import annotations

from dataclasses import asdict

import streamlit as st

from server import MAX_UPLOAD_BYTES, run_workflow, slugify


st.set_page_config(
    page_title="Investment Committee Agent",
    page_icon="IC",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .main .block-container { padding-top: 2rem; max-width: 1280px; }
      [data-testid="stSidebar"] { background: #101819; }
      [data-testid="stSidebar"] * { color: #f7faf9; }
      .metric-card {
        border: 1px solid #d9e0e4;
        background: white;
        padding: 16px;
        min-height: 92px;
      }
      .agent-card {
        border: 1px solid #d9e0e4;
        border-radius: 8px;
        background: white;
        padding: 16px;
        min-height: 220px;
      }
      .agent-kicker {
        color: #0f6b57;
        font-weight: 800;
        font-size: 0.78rem;
        text-transform: uppercase;
      }
      .disclaimer {
        border-left: 4px solid #b7791f;
        background: #fff8ea;
        padding: 12px 14px;
        color: #3d3424;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_agent(agent: dict) -> None:
    findings = "".join(f"<li>{finding}</li>" for finding in agent["findings"][:5])
    st.markdown(
        f"""
        <div class="agent-card">
          <div class="agent-kicker">Agent {agent["id"]} · {agent["confidence"]} confidence</div>
          <h4>{agent["name"].replace(" Agent", "")}</h4>
          <p>{agent["objective"]}</p>
          <ul>{findings}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


with st.sidebar:
    st.title("Investment Committee Agent")
    st.caption("Multi-agent memo builder for public and private companies.")

    with st.form("ic_workflow"):
        company = st.text_input("Company name", placeholder="Example: Datadog, Inc.")
        company_type = st.radio("Company type", ["Public", "Private"], horizontal=True)
        online_research = st.checkbox("Run online research", value=True)
        uploaded_files = st.file_uploader(
            "Upload source documents",
            type=["pdf", "docx", "txt", "md", "csv", "xlsx", "xlsm"],
            accept_multiple_files=True,
            help="CIM, 10-K, investor presentation text exports, earnings transcripts, news, CSV, XLSX, DOCX, or PDF.",
        )
        submitted = st.form_submit_button("Run IC workflow", use_container_width=True)

    st.markdown(
        """
        <div class="disclaimer">
          Demo only. Do not upload confidential documents to a public deployment.
          Output is not investment advice.
        </div>
        """,
        unsafe_allow_html=True,
    )


st.title("Investment Committee Package")
st.caption("Enter any company, upload available materials, and run the six-agent diligence workflow.")

if "result" not in st.session_state:
    st.session_state.result = None
if "error" not in st.session_state:
    st.session_state.error = None

if submitted:
    st.session_state.error = None
    if not company.strip():
        st.session_state.error = "Company name is required."
    else:
        files: list[tuple[str, bytes]] = []
        total_bytes = 0
        for uploaded_file in uploaded_files:
            raw = uploaded_file.getvalue()
            total_bytes += len(raw)
            files.append((uploaded_file.name, raw))

        if total_bytes > MAX_UPLOAD_BYTES:
            st.session_state.error = "Uploads exceed the 40MB demo limit."
        else:
            with st.status("Running investment committee agents...", expanded=True) as status:
                st.write("Agent 1: extracting company information.")
                st.write("Agent 2: building industry and competitor analysis.")
                st.write("Agent 3: identifying material risks.")
                st.write("Agent 4: drafting investment thesis.")
                st.write("Agent 5: challenging the thesis.")
                st.write("Agent 6: producing the final IC memo.")
                try:
                    st.session_state.result = run_workflow(
                        company=company,
                        company_type=company_type.lower(),
                        files=files,
                        use_online=online_research,
                    )
                    status.update(label="Workflow complete.", state="complete")
                except Exception as exc:
                    st.session_state.error = str(exc)
                    status.update(label="Workflow failed.", state="error")

if st.session_state.error:
    st.error(st.session_state.error)

result = st.session_state.result

if result is None:
    cols = st.columns(4)
    for col, label, value in zip(
        cols,
        ["Documents", "Research sources", "Agents", "Status"],
        ["0", "0", "6", "Idle"],
    ):
        with col:
            st.metric(label, value)
    st.info("Run the workflow to generate the memo.")
else:
    documents = result["documents"]
    research = result["research"]
    agents = result["agents"]
    memo = result["memo"]

    metric_cols = st.columns(4)
    metric_cols[0].metric("Documents", len(documents))
    metric_cols[1].metric("Research sources", len(research))
    metric_cols[2].metric("Agents", len(agents))
    metric_cols[3].metric("Status", "Complete")

    st.subheader(f"{result['company']} IC memo")
    st.caption(result["networkStatus"])

    agent_rows = [st.columns(3), st.columns(3)]
    for index, agent in enumerate(agents):
        with agent_rows[index // 3][index % 3]:
            render_agent(agent)

    st.divider()
    memo_tab, sources_tab, uploads_tab, raw_tab = st.tabs(
        ["Memo", "Source appendix", "Uploaded documents", "Structured output"]
    )

    with memo_tab:
        st.download_button(
            "Download memo",
            memo,
            file_name=f"{slugify(result['company'])}-ic-memo.md",
            mime="text/markdown",
            use_container_width=True,
        )
        st.markdown(memo)

    with sources_tab:
        if research:
            for item in research:
                st.markdown(f"- [{item.title}]({item.url}) — {item.source}. {item.snippet}")
        else:
            st.write("No online sources were returned in this run.")

    with uploads_tab:
        if documents:
            for doc in documents:
                st.markdown(f"**{doc.name}** · {doc.kind} · {doc.bytes:,} bytes")
                st.write(doc.preview)
        else:
            st.write("No documents uploaded.")

    with raw_tab:
        st.json(
            {
                "company": result["company"],
                "companyType": result["companyType"],
                "documents": [asdict(doc) | {"text": ""} for doc in documents],
                "research": [asdict(item) for item in research],
                "agents": agents,
                "networkStatus": result["networkStatus"],
            }
        )
