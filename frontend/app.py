"""Premium Streamlit workspace for SmartBank employees."""

import os
import json
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(page_title="SmartBank Intelligence", page_icon="◈", layout="wide", initial_sidebar_state="expanded")
API_URL = os.getenv("SMARTBANK_API_URL", "http://127.0.0.1:8000/api/v1")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
h1,h2,h3 { font-family:'Space Grotesk',sans-serif; color:#17213d; }
.block-container { max-width:1500px; padding:2.2rem 3rem 4rem; }
div[data-testid="stMetric"] { background:linear-gradient(145deg,#fff,#f7f9fd); border:1px solid #e8edf5; border-radius:16px; padding:1rem 1.1rem; box-shadow:0 8px 24px rgba(24,42,87,.05); }
div[data-testid="stMetricLabel"] { color:#71809d; font-weight:600; }
.hero { background:linear-gradient(120deg,#101b3d,#243f85 60%,#356df3); border-radius:24px; padding:2rem 2.2rem; color:#fff; margin-bottom:1.6rem; box-shadow:0 16px 40px rgba(16,27,61,.18); }
.hero h1 { color:#fff; margin:0; font-size:2.3rem; } .hero p { color:#dce6ff; margin:.4rem 0 0; }
.eyebrow { color:#8eaaff; text-transform:uppercase; letter-spacing:.14em; font-size:.72rem; font-weight:700; }
</style>
""", unsafe_allow_html=True)


def api(method: str, path: str, token: str, **kwargs) -> requests.Response:
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    return requests.request(method, f"{API_URL}{path}", headers=headers, timeout=30, **kwargs)


def metric_value(value):
    return f"₹{value:,.0f}" if isinstance(value, float) else f"{value:,}"


def show_login() -> None:
    st.markdown('<div class="hero"><div class="eyebrow">Employee intelligence platform</div><h1>Welcome to SmartBank</h1><p>Authorized analytics, policy intelligence, and operational reporting in one secure workspace.</p></div>', unsafe_allow_html=True)
    left, right = st.columns([1, 1.2])
    with left:
        st.subheader("Sign in to your workspace")
        email = st.text_input("Work email", "admin@smartbank.example.com")
        password = st.text_input("Password", "demo-password", type="password")
        if st.button("Continue to SmartBank", type="primary", use_container_width=True):
            try:
                response = requests.post(f"{API_URL}/auth/login", json={"email": email, "password": password}, timeout=10)
                if response.ok:
                    st.session_state.token = response.json()["access_token"]
                    st.session_state.messages = []
                    st.rerun()
                else:
                    st.error(response.json().get("detail", "Unable to sign in"))
            except requests.RequestException:
                st.error(f"Cannot connect to the API at {API_URL}. Start FastAPI first.")
    with right:
        st.info("Use verified banking data for employee decision support. SmartBank does not approve loans or execute transactions.")
        st.markdown("**Capabilities**\n\n• Cash-flow intelligence\n\n• Loan portfolio monitoring\n\n• Cited policy answers\n\n• Export-ready reports")


token = st.session_state.get("token")
if not token:
    with st.sidebar:
        st.markdown("### ◈ SmartBank")
        st.caption("Secure employee workspace")
    show_login()
    st.stop()

me_response = api("GET", "/employees/me", token)
if not me_response.ok:
    st.session_state.pop("token", None)
    st.rerun()
employee = me_response.json()
sessions_response = api("GET", "/assistant/sessions", token)
sessions = sessions_response.json() if sessions_response.ok else []
session_ids = {item["id"] for item in sessions}
if st.session_state.get("conversation_id") not in session_ids:
    if sessions:
        st.session_state.conversation_id = sessions[0]["id"]
    else:
        created = api("POST", "/assistant/sessions", token, json={"title": "Banking assistant"})
        if created.ok:
            st.session_state.conversation_id = created.json()["id"]
            sessions = [created.json()]
conversation_id = st.session_state.get("conversation_id")
if st.session_state.get("history_loaded_for") != conversation_id:
    history_response = api("GET", f"/assistant/sessions/{conversation_id}/messages", token) if conversation_id else api("GET", "/assistant/history", token)
    st.session_state.messages = history_response.json() if history_response.ok else []
    st.session_state.history_loaded_for = conversation_id

with st.sidebar:
    st.markdown("### ◈ SmartBank")
    st.caption("Banking intelligence workspace")
    st.divider()
    st.markdown(f"**{employee['name']}**")
    st.caption(f"{employee['role']} · Employee ID {employee['id']}")
    if sessions:
        labels = {item["id"]: item["title"] for item in sessions}
        selected = st.selectbox("Conversation", list(labels), index=list(labels).index(conversation_id), format_func=lambda value: labels[value])
        if selected != conversation_id:
            st.session_state.conversation_id = selected
            st.session_state.history_loaded_for = None
            st.rerun()
    if st.button("+ New conversation", use_container_width=True):
        created = api("POST", "/assistant/sessions", token, json={"title": "New conversation"})
        if created.ok:
            st.session_state.conversation_id = created.json()["id"]
            st.session_state.history_loaded_for = None
            st.rerun()
    page = st.radio("Workspace", ["Overview", "AI Banking Assistant", "Transaction Analytics", "Loan Management", "Customer Insights", "Branch Performance", "Reports & Downloads", "Banking Policy Centre", "Employee Management", "Audit Logs", "Settings"], label_visibility="collapsed")
    st.divider()
    if st.button("Sign out", use_container_width=True):
        st.session_state.pop("token", None)
        st.session_state.pop("history_loaded_for", None)
        st.session_state.pop("conversation_id", None)
        st.rerun()

overview_response = api("GET", "/analytics/overview", token)
if not overview_response.ok:
    st.error(overview_response.text)
    st.stop()
overview = overview_response.json()

if page == "Overview":
    st.markdown('<div class="hero"><div class="eyebrow">Your command centre is ready</div><h1>Banking overview</h1><p>Verified operational intelligence for the last 30 days.</p></div>', unsafe_allow_html=True)
    cols = st.columns(6)
    for col, label, key in zip(cols, ["Deposits", "Withdrawals", "Net cash flow", "Loan portfolio", "Active loans", "Overdue loans"], ["total_deposits", "total_withdrawals", "net_cash_flow", "loan_portfolio", "active_loans", "overdue_loans"]):
        col.metric(label, metric_value(overview[key]))
    st.divider()
    left, right = st.columns([1.4, 1])
    with left:
        st.subheader("Cash-flow trend")
        trend = api("GET", "/analytics/trends", token).json()
        if trend:
            chart = px.area(pd.DataFrame(trend), x="date", y="amount", color="type", markers=True, color_discrete_sequence=["#356df3", "#17b897", "#f1a23c", "#8d65e8"])
            chart.update_layout(height=360, margin=dict(l=0, r=0, t=10, b=0), legend_title_text="")
            st.plotly_chart(chart, use_container_width=True)
        else:
            st.info("No trend data available.")
    with right:
        st.subheader("Loan health")
        loan_data = api("GET", "/analytics/loans", token).json()
        if loan_data:
            frame = pd.DataFrame([{"status": key, **value} for key, value in loan_data.items()])
            chart = px.pie(frame, names="status", values="count", hole=.62, color_discrete_sequence=["#356df3", "#17b897", "#f16d6d"])
            chart.update_layout(height=360, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(chart, use_container_width=True)
    st.subheader("Recent activity")
    st.dataframe(pd.DataFrame(api("GET", "/transactions/recent", token).json()), use_container_width=True, hide_index=True)

elif page == "AI Banking Assistant":
    st.markdown('<div class="hero"><div class="eyebrow">Supervisor · Analytics · Policy · Reports</div><h1>AI Banking Assistant</h1><p>Ask naturally. Answers are grounded in authorized tools or cited policy sources.</p></div>', unsafe_allow_html=True)
    if "messages" not in st.session_state:
        st.session_state.messages = []
    stream_enabled = st.toggle("Stream response", value=True, help="Display assistant text as it arrives over SSE.")
    suggestions = ["Show today’s cash inflow and outflow", "Which branches have the highest transaction volume?", "What is the personal loan procedure?", "Show customers with overdue loans"]
    st.caption("Suggested questions")
    suggestion_cols = st.columns(4)
    for col, suggestion in zip(suggestion_cols, suggestions):
        if col.button(suggestion, key=f"suggest_{suggestion}", use_container_width=True):
            st.session_state.pending_question = suggestion
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("sources"):
                source = message["sources"][0]
                st.caption(f"Source: {source['source']} · page {source['page']}")
            if message.get("data"):
                data_frame = pd.DataFrame(message["data"] if isinstance(message["data"], list) else [message["data"]])
                st.dataframe(data_frame, use_container_width=True, hide_index=True)
    if st.button("Archive this conversation"):
        response = api("DELETE", f"/assistant/sessions/{conversation_id}", token)
        if response.ok:
            st.session_state.messages = []
            st.session_state.pop("conversation_id", None)
            st.session_state.history_loaded_for = None
            st.rerun()
    question = st.chat_input("Ask about banking analytics or policy") or st.session_state.pop("pending_question", None)
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.status("Routing your question to authorized tools…", expanded=False):
                if stream_enabled:
                    response = requests.post(f"{API_URL}/assistant/stream", headers={"Authorization": f"Bearer {token}"}, params={"query": question, "session_id": conversation_id}, stream=True, timeout=30)
                    result = {"mode": "analytics", "data": None, "sources": []}
                    streamed = ""
                    if response.ok:
                        for line in response.iter_lines(decode_unicode=True):
                            if not line or not line.startswith("data: "):
                                continue
                            event = json.loads(line[6:])
                            streamed += event.get("token", "")
                            result.update({key: event[key] for key in ("mode", "data", "sources") if key in event})
                        response_data = None
                    else:
                        response_data = response
                else:
                    response = api("POST", "/assistant/query", token, params={"query": question, "session_id": conversation_id})
                    response_data = response
            if response.ok:
                if not stream_enabled:
                    result = response.json()
                if result.get("sources"):
                    source = result["sources"][0]
                    content = f"{streamed if stream_enabled else result['answer']}\n\n**{source['source']} · page {source['page']}**\n\n{source['excerpt']}"
                    st.markdown(content)
                    st.session_state.messages.append({"role": "assistant", "content": content, "sources": result["sources"]})
                else:
                    content = streamed if stream_enabled else result["answer"]
                    st.markdown(content)
                    data = result.get("data")
                    if data:
                        data_frame = pd.DataFrame(data if isinstance(data, list) else [data])
                        if isinstance(data, list) and data and {"inflow", "outflow", "net_cash_flow"}.issubset(data[0]):
                            k1, k2, k3, k4 = st.columns(4)
                            k1.metric("Cash inflow", metric_value(data[0]["inflow"]))
                            k2.metric("Cash outflow", metric_value(data[0]["outflow"]))
                            k3.metric("Net cash flow", metric_value(data[0]["net_cash_flow"]))
                            k4.metric("Transactions", data[0]["transaction_count"])
                        st.dataframe(data_frame, use_container_width=True, hide_index=True)
                    st.session_state.messages.append({"role": "assistant", "content": content, "data": data})
            else:
                st.error(response_data.text if stream_enabled and response_data is not None else response.text)

elif page == "Transaction Analytics":
    st.title("Transaction analytics")
    start = st.date_input("Start date", date.today() - timedelta(days=30), key="tx_start")
    end = st.date_input("End date", date.today(), key="tx_end")
    response = api("GET", "/analytics/trends", token, params={"start": start, "end": end})
    if response.ok and response.json():
        frame = pd.DataFrame(response.json())
        st.plotly_chart(px.line(frame, x="date", y="amount", color="type", markers=True), use_container_width=True)
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("No transactions found for this date range.")

elif page == "Loan Management":
    st.title("Loan management")
    overdue = api("GET", "/analytics/overdue-loans", token).json()
    st.metric("Overdue accounts", len(overdue))
    st.dataframe(pd.DataFrame(overdue), use_container_width=True, hide_index=True)

elif page == "Customer Insights":
    st.title("Customer insights")
    search = st.text_input("Search synthetic customers", placeholder="Customer name or customer number")
    customers_response = api("GET", "/customers", token, params={"search": search} if search else {})
    if customers_response.ok:
        st.dataframe(pd.DataFrame(customers_response.json()), use_container_width=True, hide_index=True)
    else:
        st.error(customers_response.text)

elif page == "Branch Performance":
    st.title("Branch performance")
    frame = pd.DataFrame(api("GET", "/analytics/branches", token).json())
    if not frame.empty:
        st.plotly_chart(px.bar(frame, x="branch", y="volume", color="transactions", color_continuous_scale="Blues"), use_container_width=True)
        st.dataframe(frame, use_container_width=True, hide_index=True)

elif page == "Reports & Downloads":
    st.title("Reports & downloads")
    report_type = st.selectbox("Report period", ["Daily operations", "Weekly transactions", "Monthly transactions", "Custom range"])
    default_end = date.today()
    default_start = {"Daily operations": default_end, "Weekly transactions": default_end - timedelta(days=6), "Monthly transactions": default_end - timedelta(days=29)}.get(report_type, default_end - timedelta(days=30))
    start = st.date_input("Report start", default_start, key="report_start")
    end = st.date_input("Report end", default_end, key="report_end")
    params = {"start": start, "end": end}
    summary = api("GET", "/reports/summary", token, params=params).json()
    st.metric("Transactions in report", summary.get("transaction_count", 0))
    csv_response = api("GET", "/reports/transactions.csv", token, params=params)
    xlsx_response = api("GET", "/reports/transactions.xlsx", token, params=params)
    pdf_response = api("GET", "/reports/operations.pdf", token, params=params)
    a, b, c = st.columns(3)
    a.download_button("Download CSV", csv_response.content, "smartbank-transactions.csv", "text/csv", use_container_width=True)
    b.download_button("Download Excel", xlsx_response.content, "smartbank-transactions.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    c.download_button("Download PDF", pdf_response.content, "smartbank-operations.pdf", "application/pdf", use_container_width=True)
    st.json(summary)
    st.subheader("Specialized reports")
    r1, r2, r3 = st.columns(3)
    branch_file = api("GET", "/reports/branch-performance.csv", token)
    loan_file = api("GET", "/reports/loan-portfolio.csv", token)
    overdue_file = api("GET", "/reports/overdue-loans.csv", token)
    r1.download_button("Branch performance", branch_file.content, "branch-performance.csv", "text/csv", use_container_width=True)
    r2.download_button("Loan portfolio", loan_file.content, "loan-portfolio.csv", "text/csv", use_container_width=True)
    r3.download_button("Overdue loans", overdue_file.content, "overdue-loans.csv", "text/csv", use_container_width=True)

elif page == "Banking Policy Centre":
    st.title("Banking policy centre")
    query = st.text_input("Search internal policies", "loan procedure")
    if query:
        results = api("GET", "/policies/search", token, params={"query": query}).json().get("results", [])
        if results:
            result = results[0]
            st.success(f"Best match: {result['source']}")
            st.markdown(result["excerpt"])
            st.caption(f"Page {result['page']} · Relevance score {result['score']}")
        else:
            st.warning("No matching policy was found.")

elif page == "Employee Management":
    st.title("Employee management")
    st.caption("Employee directory access is restricted to authorized roles.")
    st.info(f"Signed in as {employee['name']} · {employee['role']}")
    response = api("GET", "/employees", token)
    if response.ok:
        st.dataframe(pd.DataFrame(response.json()), use_container_width=True, hide_index=True)
    else:
        st.error(response.json().get("detail", response.text))

elif page == "Settings":
    st.title("Settings")
    st.write({"API endpoint": API_URL, "employee_id": employee["id"], "role": employee["role"], "data_mode": "read-only decision support"})

elif page == "Audit Logs":
    st.title("Audit logs")
    response = api("GET", "/audit-logs", token)
    if response.ok:
        st.dataframe(pd.DataFrame(response.json()), use_container_width=True, hide_index=True)
    else:
        st.error(response.json().get("detail", response.text))
