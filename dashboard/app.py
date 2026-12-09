
import sys
from pathlib import Path

# Allow imports from the project root
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd
import plotly.express as px

from database.mongodb import (
    users_collection,
    devices_collection,
    servers_collection,
    incidents_collection
)

from database.redis_db import redis_client

from database.cassandra_db import get_session, close, count_rows
from queries.cassandra_queries import get_events_by_user

from queries.mongodb_queries import (
    get_database_statistics,
    count_incidents_by_severity,
    get_unresolved_incidents
)

from queries.redis_queries import (
    record_failed_login,
    calculate_risk_score,
    create_security_alert
)

from queries.neo4j_queries import (
    get_user_server_access,
    get_user_incidents
)


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="CyberSentinel",
    page_icon="🛡️",
    layout="wide"
)

st.title("🛡️ CyberSentinel")
st.caption("Intelligent Cyber Threat Detection and Response")
st.divider()


# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

@st.cache_data(ttl=30)
def load_mongodb_statistics():
    return get_database_statistics()


statistics = load_mongodb_statistics()

users = list(
    users_collection.find(
        {},
        {"_id": 0, "user_id": 1, "username": 1}
    )
)

incidents = list(incidents_collection.find({}, {"_id": 0}))

selected_user = None

if users:
    user_options = {
        user["user_id"]: user.get("username", user["user_id"])
        for user in users
    }

    selected_user = st.sidebar.selectbox(
        "Select a user",
        options=list(user_options.keys()),
        format_func=lambda x: f"{user_options[x]} ({x})"
    )

st.sidebar.divider()
st.sidebar.caption("CyberSentinel · NoSQL Project")
st.sidebar.caption("MongoDB | Redis | Cassandra | Neo4j")


# --------------------------------------------------
# OVERVIEW KPIs
# --------------------------------------------------

st.subheader("Security Overview")

col1, col2, col3, col4, col5 = st.columns(5)

col1.metric("Users", statistics["users"])
col2.metric("Devices", statistics["devices"])
col3.metric("Servers", statistics["servers"])
col4.metric("Incidents", statistics["incidents"])

try:
    cassandra_session = get_session()
    cassandra_counts = count_rows(cassandra_session)
    close(cassandra_session)
    event_rows = cassandra_counts["events_by_user"]
except Exception as error:
    event_rows = 0
    st.warning(f"Cassandra unavailable: {error}")

col5.metric("Security Events", event_rows)

st.divider()


# --------------------------------------------------
# TABS
# --------------------------------------------------

overview_tab, incidents_tab, security_tab, events_tab, graph_tab = st.tabs([
    "📊 Overview",
    "🚨 Incidents",
    "🔐 Security Monitoring",
    "📜 Event History",
    "🕸️ Network Graph"
])


# --------------------------------------------------
# OVERVIEW TAB
# --------------------------------------------------

with overview_tab:

    st.subheader("Incident Distribution")

    severity_data = count_incidents_by_severity()

    if severity_data:
        df_severity = pd.DataFrame([
            {
                "Severity": item["_id"],
                "Total": item["total"]
            }
            for item in severity_data
        ])

        fig = px.pie(
            df_severity,
            names="Severity",
            values="Total",
            title="Incidents by Severity",
            hole=0.4
        )

        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No incident data available.")

    st.subheader("Database Status")

    db_col1, db_col2, db_col3, db_col4 = st.columns(4)

    db_col1.success("MongoDB connected")
    db_col2.success("Redis connected")
    db_col3.success("Cassandra connected")
    db_col4.success("Neo4j connected")


# --------------------------------------------------
# INCIDENTS TAB
# --------------------------------------------------

with incidents_tab:

    st.subheader("Incident Management")

    if incidents:
        df_incidents = pd.DataFrame(incidents)

        if "severity" in df_incidents.columns:
            severities = ["All"] + sorted(
                df_incidents["severity"].dropna().unique().tolist()
            )

            selected_severity = st.selectbox(
                "Filter by severity",
                severities
            )

            if selected_severity != "All":
                df_incidents = df_incidents[
                    df_incidents["severity"] == selected_severity
                ]

        st.dataframe(
            df_incidents,
            use_container_width=True,
            hide_index=True
        )

    st.subheader("Unresolved Incidents")

    unresolved = get_unresolved_incidents()

    st.metric("Unresolved incidents", len(unresolved))

    if unresolved:
        st.dataframe(
            pd.DataFrame(unresolved),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.success("No unresolved incidents.")


# --------------------------------------------------
# SECURITY MONITORING TAB
# --------------------------------------------------

with security_tab:

    st.subheader("Failed Login Simulation")

    if selected_user:

        st.write(f"Selected user: **{selected_user}**")

        st.info(
            "Each simulated failed login adds 20 points to the user's "
            "risk score. At 60 points, a security alert is generated."
        )

        if st.button("Simulate Failed Login", type="primary"):

            attempts = record_failed_login(selected_user)
            risk_score = calculate_risk_score(selected_user)

            if risk_score >= 60:
                create_security_alert(
                    selected_user,
                    attempts,
                    risk_score
                )

            st.success(
                f"Failed attempts: {attempts} | Risk score: {risk_score}/100"
            )

            if risk_score >= 60:
                st.warning("Security alert generated!")

            st.rerun()

        attempts_key = f"failed_logins:{selected_user}"
        score_key = f"risk_score:{selected_user}"

        attempts = int(redis_client.get(attempts_key) or 0)
        score = float(redis_client.get(score_key) or 0)

        col1, col2 = st.columns(2)

        col1.metric("Failed login attempts", attempts)
        col2.metric("Risk Score", f"{score:.0f}/100")

        st.progress(min(int(score), 100))

        alert = redis_client.hgetall(f"alert:{selected_user}")

        if alert:
            st.error("🚨 " + alert.get("message", "Security alert"))
            st.write("Alert details:", alert)
        else:
            st.success("No active security alert for this user.")

    st.divider()

    st.subheader("All Active Redis Alerts")

    alert_keys = list(redis_client.scan_iter(match="alert:*"))

    if alert_keys:
        alert_records = [
            redis_client.hgetall(key)
            for key in alert_keys
        ]

        st.dataframe(
            pd.DataFrame(alert_records),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("No active alerts in Redis.")


# --------------------------------------------------
# EVENT HISTORY TAB
# --------------------------------------------------

with events_tab:

    st.subheader("Security Event History — Cassandra")

    if selected_user:

        if st.button("Load User Events"):

            session = None

            try:
                session = get_session()

                event_results = get_events_by_user(
                    session,
                    selected_user,
                    limit=50
                )

                if event_results:
                    df_events = pd.DataFrame(event_results)

                    st.metric("Events retrieved", len(df_events))

                    st.dataframe(
                        df_events,
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.info("No events found for this user.")

            except Exception as error:
                st.error(f"Could not load events: {error}")

            finally:
                if session:
                    close(session)


# --------------------------------------------------
# NETWORK GRAPH TAB
# --------------------------------------------------

with graph_tab:

    st.subheader("User and Server Relationships — Neo4j")

    if selected_user:

        if st.button("Explore User Connections"):

            try:
                access = get_user_server_access(selected_user)
                user_incidents = get_user_incidents(selected_user)

                st.markdown("#### Connected Servers")

                if access:
                    st.dataframe(
                        pd.DataFrame(access),
                        use_container_width=True,
                        hide_index=True
                    )
                    st.metric("Connected servers", len(access))
                else:
                    st.info("No server connections found.")

                st.markdown("#### Related Security Incidents")

                if user_incidents:
                    st.dataframe(
                        pd.DataFrame(user_incidents),
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.info("No incidents found for this user.")

            except Exception as error:
                st.error(f"Neo4j query failed: {error}")


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "CyberSentinel | Polyglot NoSQL Database Management Project"
)
