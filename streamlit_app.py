"""Hosted Streamlit dashboard backed by Supabase."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from src.dashboard_store import (
    enabled as supabase_enabled,
    fetch_metrics,
    fetch_posts,
    save_manual_metrics,
)

st.set_page_config(
    page_title="LinkedIn Automation Command Center",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)

def secret(name: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return os.getenv(name, default)


def require_login() -> None:
    password = secret("DASHBOARD_PASSWORD")
    if not password:
        st.error("Dashboard is locked: configure DASHBOARD_PASSWORD in Streamlit app secrets.")
        st.stop()
    if st.session_state.get("dashboard_authenticated"):
        return
    st.title("🔐 LinkedIn Automation Command Center")
    entered = st.text_input("Dashboard password", type="password")
    if st.button("Sign in", type="primary"):
        if entered and entered == password:
            st.session_state["dashboard_authenticated"] = True
            st.rerun()
        st.error("Incorrect password.")
    st.stop()


require_login()
st.title("🚀 LinkedIn Automation Command Center")
st.caption("Live content and publication records from Supabase · LinkedIn insights are labelled by their actual source.")

if not supabase_enabled():
    st.error("Supabase is not configured. Add SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to Streamlit app secrets.")
    st.stop()

@st.cache_data(ttl=60)
def load_data():
    return fetch_posts(), fetch_metrics()

try:
    posts, metric_rows = load_data()
except Exception as exc:
    st.error(f"Could not read dashboard data from Supabase: {exc}")
    st.stop()

posts_df = pd.DataFrame(posts)
metrics_df = pd.DataFrame(metric_rows)
published = posts_df[posts_df["status"] == "published"] if not posts_df.empty else pd.DataFrame()
drafts = posts_df[posts_df["status"] == "draft"] if not posts_df.empty else pd.DataFrame()
approved = posts_df[posts_df["quality_approved"] == True] if not posts_df.empty else pd.DataFrame()

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total posts", len(posts_df))
m2.metric("Published", len(published))
m3.metric("Drafts", len(drafts))
m4.metric("Quality approved", len(approved))

st.info("LinkedIn Community Management API analytics are not connected. All insight figures below are manually entered from LinkedIn analytics and are explicitly labelled as manual.")

tabs = st.tabs(["Overview", "Content library", "Post insights", "Automation runs", "Setup"])

with tabs[0]:
    st.subheader("Publishing overview")
    if not posts_df.empty:
        st.dataframe(
            posts_df[["title", "status", "quality_score", "quality_approved", "published_at", "post_urn"]],
            use_container_width=True, hide_index=True,
        )
        if not metrics_df.empty:
            totals = metrics_df[["impressions", "members_reached", "reactions", "comments", "reposts"]].sum()
            cols = st.columns(5)
            for col, field in zip(cols, totals.index):
                col.metric(f"Manual {field.replace('_',' ').title()}", f"{int(totals[field]):,}")
    else:
        st.info("No posts have synced yet. Run the GitHub Actions workflow after configuring Supabase.")

with tabs[1]:
    st.subheader("Generated content")
    if posts_df.empty:
        st.info("No content available yet.")
    else:
        options = {f"{row['title']} · {row['status']}": row for row in posts}
        selected_label = st.selectbox("Choose a post", list(options))
        item = options[selected_label]
        left, right = st.columns([3, 2])
        with left:
            st.text_area("LinkedIn post", item.get("post_text", ""), height=360)
            st.write("Source:", item.get("source_url") or "Not recorded")
            if item.get("post_urn"):
                url = "https://www.linkedin.com/feed/update/" + item["post_urn"] + "/"
                st.link_button("Open LinkedIn post", url)
            st.write("Quality score:", item.get("quality_score", "Not reviewed"))
            st.write("Quality approved:", bool(item.get("quality_approved")))
            with st.expander("Quality review details"):
                st.json(item.get("quality_review") or {})
        with right:
            if item.get("image_url"):
                st.image(item["image_url"], caption="Generated LinkedIn artwork", use_container_width=True)
            else:
                st.caption("No image URL stored.")

with tabs[2]:
    st.subheader("Post insights")
    st.caption("Source: manually entered by you from LinkedIn analytics. These are not live API metrics.")
    if not posts:
        st.info("Publish a post before adding its metrics.")
    else:
        published_options = {
            f"{p['title']} ({p.get('published_at') or 'publication date unavailable'})": p["slug"]
            for p in posts if p.get("status") == "published"
        }
        if published_options:
            with st.form("manual_insights"):
                label = st.selectbox("Published post", list(published_options))
                c1, c2, c3 = st.columns(3)
                impressions = c1.number_input("Impressions", min_value=0, step=1)
                reached = c2.number_input("Members reached", min_value=0, step=1)
                reactions = c3.number_input("Reactions", min_value=0, step=1)
                c4, c5 = st.columns(2)
                comments = c4.number_input("Comments", min_value=0, step=1)
                reposts = c5.number_input("Reposts", min_value=0, step=1)
                notes = st.text_input("Notes (optional)")
                saved = st.form_submit_button("Save manual insights", type="primary")
                if saved:
                    try:
                        save_manual_metrics(
                            published_options[label],
                            {"impressions": impressions, "members_reached": reached,
                             "reactions": reactions, "comments": comments, "reposts": reposts},
                            notes,
                        )
                        st.success("Manual metrics saved to Supabase.")
                        st.cache_data.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not save metrics: {exc}")
        if not metrics_df.empty:
            st.subheader("Recorded manual metrics")
            st.dataframe(metrics_df, use_container_width=True, hide_index=True)
            numeric = ["impressions", "members_reached", "reactions", "comments", "reposts"]
            for col in numeric:
                if col in metrics_df:
                    metrics_df[col] = pd.to_numeric(metrics_df[col], errors="coerce").fillna(0)
            st.bar_chart(metrics_df.groupby("post_slug")[numeric].sum())
        else:
            st.info("No manually entered insights yet.")

with tabs[3]:
    st.subheader("GitHub Actions execution history")
    st.caption("Fetched from the public GitHub Actions API. This is workflow status, not LinkedIn analytics.")
    repo = secret("GITHUB_REPOSITORY", "Pratham0145/linkedin-post-agent")
    workflow = "daily-linkedin.yml"
    api = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/runs"
    try:
        response = requests.get(api, params={"per_page": 20}, headers={"Accept": "application/vnd.github+json"}, timeout=15)
        response.raise_for_status()
        runs = response.json().get("workflow_runs", [])
        if runs:
            run_df = pd.DataFrame([{
                "Run": run.get("run_number"),
                "Event": run.get("event"),
                "Status": run.get("status"),
                "Conclusion": run.get("conclusion") or "running",
                "Started": run.get("run_started_at"),
                "URL": run.get("html_url"),
            } for run in runs])
            st.dataframe(run_df, use_container_width=True, hide_index=True,
                         column_config={"URL": st.column_config.LinkColumn("GitHub run")})
        else:
            st.info("No workflow runs returned.")
    except Exception as exc:
        st.warning(f"GitHub Actions history unavailable: {exc}")

with tabs[4]:
    st.subheader("Connection and data status")
    st.success("Supabase connection configured.")
    st.write("Repository:", secret("GITHUB_REPOSITORY", "Pratham0145/linkedin-post-agent"))
    st.write("LinkedIn API analytics: Not connected / not approved.")
    st.write("Metrics source: Manual entry from LinkedIn analytics.")
    st.write("Refresh interval: 60 seconds for cached dashboard data.")
    st.warning("Keep the Supabase service-role key and dashboard password in Streamlit Secrets and GitHub Actions Secrets only. Never commit them to Git.")
