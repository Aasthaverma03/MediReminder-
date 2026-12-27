"""Reports — Interactive Plotly adherence analytics, trends, and streaks."""

from __future__ import annotations

from datetime import date, timedelta

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Reports", icon="📈")

ui.render_hero(
    "📈 Adherence Reports",
    "Track weekly medication adherence trends, spot missed-dose patterns by medicine or time of day, and export summaries.",
)

meds = db.get_medicines(active_only=False)
today = date.today()

c1, c2 = st.columns([1.2, 1.8])
with c1:
    days_option = st.selectbox(
        "Reporting Period",
        ["Last 7 Days", "Last 14 Days", "Last 30 Days"],
        index=1,
    )
    days_map = {"Last 7 Days": 7, "Last 14 Days": 14, "Last 30 Days": 30}
    span = days_map[days_option]
    start_d = today - timedelta(days=span - 1)
    end_d = today
with c2:
    med_map = {"All Medicines": None}
    for m in meds:
        med_map[f"{m['name']} ({m['dosage']})"] = int(m["id"])
    selected_med_label = st.selectbox("Filter by Medicine", list(med_map.keys()))
    selected_med_id = med_map[selected_med_label]

report = reminder.compute_adherence_report(start_d, end_d, medicine_id=selected_med_id, include_private=True)

if report["total_due"] == 0:
    ui.render_empty_state(
        "📊",
        "Not enough data to generate charts",
        "Add medicines and log doses to unlock interactive weekly adherence reports.",
    )
    st.stop()

k1, k2, k3, k4 = st.columns(4)
with k1:
    adh_color = "#166534" if report["adherence_pct"] >= 80 else ("#B45309" if report["adherence_pct"] >= 60 else "#991B1B")
    ui.render_kpi_card("Adherence Rate", f"{report['adherence_pct']:.1f}%", f"{report['taken']}/{report['total_due']} due doses taken", adh_color)
with k2:
    ui.render_kpi_card("Current Streak", f"{report['current_streak']} days", "Days with ≥80% adherence", "#0F766E")
with k3:
    ui.render_kpi_card("Best Streak", f"{report['best_streak']} days", f"In {days_option.lower()}", "#0369A1")
with k4:
    ui.render_kpi_card("Missed Doses", str(report["missed"]), f"{report['skipped']} skipped • {report['upcoming']} upcoming later", "#991B1B" if report["missed"] else "#0F766E")

st.markdown("")

col_trend, col_donut = st.columns([2, 1], gap="large")

with col_trend:
    st.markdown('<div class="medi-section-title">Daily Dose Breakdown & Adherence %</div>', unsafe_allow_html=True)
    daily_df = report["daily_df"]
    fig_trend = go.Figure()
    fig_trend.add_bar(name="Taken", x=daily_df["date"], y=daily_df["Taken"], marker_color="#10B981")
    fig_trend.add_bar(name="Missed", x=daily_df["date"], y=daily_df["Missed"], marker_color="#EF4444")
    fig_trend.add_bar(name="Skipped", x=daily_df["date"], y=daily_df["Skipped"], marker_color="#94A3B8")
    if daily_df["Snoozed"].sum() > 0:
        fig_trend.add_bar(name="Snoozed", x=daily_df["date"], y=daily_df["Snoozed"], marker_color="#8B5CF6")

    fig_trend.add_trace(
        go.Scatter(
            name="Adherence %",
            x=daily_df["date"],
            y=daily_df["Adherence"],
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#0F766E", width=2.5),
            marker=dict(size=6),
            hovertemplate="%{x}: <b>%{y:.1f}%</b><extra></extra>",
        )
    )
    fig_trend.update_layout(
        barmode="stack",
        height=350,
        margin=dict(t=20, b=30, l=20, r=20),
        yaxis=dict(title="Doses"),
        yaxis2=dict(title="Adherence %", overlaying="y", side="right", range=[0, 108], showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(248,250,252,0.7)",
    )
    st.plotly_chart(fig_trend, width="stretch")

with col_donut:
    st.markdown('<div class="medi-section-title">Overall Distribution</div>', unsafe_allow_html=True)
    status_items = [
        ("Taken", report["taken"], "#10B981"),
        ("Missed", report["missed"], "#EF4444"),
        ("Skipped", report["skipped"], "#94A3B8"),
        ("Snoozed", report["snoozed"], "#8B5CF6"),
    ]
    status_items = [x for x in status_items if x[1] > 0]
    fig_donut = go.Figure(
        data=[
            go.Pie(
                labels=[x[0] for x in status_items],
                values=[x[1] for x in status_items],
                hole=0.6,
                marker=dict(colors=[x[2] for x in status_items]),
                textinfo="percent",
            )
        ]
    )
    fig_donut.update_layout(
        height=350,
        margin=dict(t=20, b=20, l=10, r=10),
        legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
        annotations=[
            dict(
                text=f"<b>{report['adherence_pct']:.0f}%</b><br><span style='font-size:11px;color:#64748B;'>Adherence</span>",
                x=0.5,
                y=0.5,
                font=dict(size=20, color="#0F172A"),
                showarrow=False,
            )
        ],
        paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig_donut, width="stretch")

col_med_chart, col_slot_chart = st.columns(2, gap="large")

with col_med_chart:
    st.markdown('<div class="medi-section-title">Adherence by Medicine</div>', unsafe_allow_html=True)
    med_df = report["by_medicine_df"]
    if not med_df.empty:
        fig_med = px.bar(
            med_df,
            x="Adherence",
            y="Medicine",
            orientation="h",
            color="Adherence",
            range_x=[0, 105],
            color_continuous_scale=["#EF4444", "#F59E0B", "#10B981"],
            range_color=[40, 100],
            text=med_df["Adherence"].apply(lambda v: f"{v:.0f}%"),
        )
        fig_med.update_layout(
            height=300,
            margin=dict(t=15, b=20, l=10, r=20),
            coloraxis_showscale=False,
            xaxis_title="Adherence %",
            yaxis_title="",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(248,250,252,0.7)",
        )
        fig_med.update_traces(textposition="outside")
        st.plotly_chart(fig_med, width="stretch")

with col_slot_chart:
    st.markdown('<div class="medi-section-title">Adherence by Time of Day</div>', unsafe_allow_html=True)
    slot_df = report["by_slot_df"]
    if not slot_df.empty:
        fig_slot = px.bar(
            slot_df,
            x="Slot",
            y="Adherence",
            color="Slot",
            range_y=[0, 108],
            color_discrete_map={
                "Morning": "#0F766E",
                "Afternoon": "#14B8A6",
                "Evening": "#0284C7",
                "Night": "#6366F1",
            },
            text=slot_df["Adherence"].apply(lambda v: f"{v:.0f}%"),
        )
        fig_slot.update_layout(
            height=300,
            margin=dict(t=15, b=20, l=10, r=20),
            showlegend=False,
            xaxis_title="",
            yaxis_title="Adherence %",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(248,250,252,0.7)",
        )
        fig_slot.update_traces(textposition="outside")
        st.plotly_chart(fig_slot, width="stretch")

with st.expander("📋 View & Export Daily Summary Table"):
    st.dataframe(report["daily_df"], width="stretch", hide_index=True)
    csv_bytes = report["daily_df"].to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇️ Download Report CSV",
        data=csv_bytes,
        file_name=f"medireminder_report_{start_d.isoformat()}_{end_d.isoformat()}.csv",
        mime="text/csv",
    )