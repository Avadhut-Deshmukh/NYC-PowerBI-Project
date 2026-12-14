"""Step 6: Stakeholder Streamlit Dashboard styled after the reference BI workspace."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import ProjectConfig, load_config
from src.evaluate import evaluate_review_csv
from src.quality import parse_named_queries

PALETTE = {
    "bg": "#FFFFFF",
    "sidebar": "#F7F8FA",
    "card": "#FFFFFF",
    "border": "#E6E9EF",
    "track": "#EBEEF3",
    "text": "#18202C",
    "muted": "#6B7280",
    "blue": "#5B7CFA",
    "sky": "#4DA3FF",
    "purple": "#A78BFA",
    "orange": "#FFA45B",
    "teal": "#2DD4BF",
    "mint_bg": "#E6FBF3",
    "mint_fg": "#0D9488",
    "rose_bg": "#FEECEC",
    "rose_fg": "#DC2626",
}


def inject_custom_css() -> None:
    """Apply crisp Power BI-style workspace styling matching the reference UI."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            color: {PALETTE["text"]};
        }}
        .stApp {{
            background-color: {PALETTE["bg"]};
        }}
        [data-testid="stHeader"] {{
            background: transparent;
            height: 2.2rem;
        }}
        .block-container {{
            padding-top: 1.4rem;
            padding-bottom: 1.5rem;
            padding-left: 2rem;
            padding-right: 2rem;
            max-width: 1440px;
        }}
        [data-testid="stSidebar"] {{
            background-color: {PALETTE["sidebar"]};
            border-right: 1px solid {PALETTE["border"]};
        }}
        [data-testid="stSidebar"] > div:first-child {{
            padding-top: 1.2rem;
        }}
        .top-breadcrumb {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding-bottom: 0.65rem;
            border-bottom: 1px solid {PALETTE["border"]};
            margin-bottom: 0.9rem;
        }}
        .crumb-text {{
            font-size: 0.92rem;
            color: {PALETTE["muted"]};
            font-weight: 500;
        }}
        .crumb-text strong {{
            color: {PALETTE["text"]};
            font-weight: 650;
        }}
        .trial-badge {{
            font-size: 0.78rem;
            color: {PALETTE["muted"]};
            background: #F8FAFC;
            border: 1px solid {PALETTE["border"]};
            border-radius: 8px;
            padding: 4px 10px;
        }}
        .trial-badge span {{
            color: #D97706;
            font-weight: 600;
        }}
        .kpi-card {{
            background: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 12px;
            padding: 16px 20px;
            box-shadow: 0 1px 2px rgba(16, 24, 40, 0.03);
            position: relative;
        }}
        .kpi-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }}
        .kpi-title {{
            font-size: 0.82rem;
            font-weight: 600;
            color: #374151;
        }}
        .dots-btn {{
            color: #9CA3AF;
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 0 7px;
            font-size: 0.85rem;
            line-height: 1.4;
        }}
        .kpi-main {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .kpi-value {{
            font-size: 2.0rem;
            font-weight: 700;
            color: #111827;
            letter-spacing: -0.02em;
            line-height: 1.1;
        }}
        .pill-mint {{
            background: {PALETTE["mint_bg"]};
            color: {PALETTE["mint_fg"]};
            font-size: 0.72rem;
            font-weight: 600;
            padding: 2px 7px;
            border-radius: 6px;
        }}
        .pill-rose {{
            background: {PALETTE["rose_bg"]};
            color: {PALETTE["rose_fg"]};
            font-size: 0.72rem;
            font-weight: 600;
            padding: 2px 7px;
            border-radius: 6px;
        }}
        .kpi-sub {{
            font-size: 0.78rem;
            color: {PALETTE["muted"]};
            margin-top: 8px;
        }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
            background: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]} !important;
            border-radius: 12px !important;
            box-shadow: 0 1px 2px rgba(16, 24, 40, 0.03);
        }}
        .card-head-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }}
        .card-title {{
            font-size: 0.94rem;
            font-weight: 650;
            color: {PALETTE["text"]};
        }}
        .agency-row {{
            margin-bottom: 13px;
        }}
        .agency-row-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.82rem;
            margin-bottom: 5px;
        }}
        .agency-name {{
            font-weight: 600;
            color: #1F2937;
            display: flex;
            align-items: center;
            gap: 7px;
        }}
        .agency-badge {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 20px;
            height: 16px;
            border-radius: 4px;
            font-size: 0.62rem;
            font-weight: 700;
            color: #FFFFFF;
        }}
        .agency-metric {{
            font-weight: 650;
            color: #111827;
        }}
        .agency-delta-pos {{
            color: {PALETTE["mint_fg"]};
            font-weight: 600;
            margin-left: 4px;
            font-size: 0.75rem;
        }}
        .agency-delta-warn {{
            color: {PALETTE["rose_fg"]};
            font-weight: 600;
            margin-left: 4px;
            font-size: 0.75rem;
        }}
        .bar-track {{
            width: 100%;
            height: 15px;
            background: {PALETTE["track"]};
            border-radius: 999px;
            display: flex;
            align-items: center;
            padding: 2px;
        }}
        .bar-fill {{
            height: 11px;
            border-radius: 999px;
        }}
        .bar-tick {{
            width: 2.5px;
            height: 13px;
            border-radius: 2px;
            margin-left: 3px;
        }}
        .split-stats-box {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            border: 1px solid {PALETTE["border"]};
            border-radius: 8px;
            margin-bottom: 6px;
            background: #FCFDFF;
        }}
        .split-stat-cell {{
            padding: 10px 14px;
        }}
        .split-stat-cell:first-child {{
            border-right: 1px solid {PALETTE["border"]};
        }}
        .split-stat-label {{
            font-size: 0.76rem;
            color: {PALETTE["muted"]};
            margin-bottom: 2px;
        }}
        .split-stat-val {{
            font-size: 1.05rem;
            font-weight: 700;
            color: #111827;
        }}
        .sidebar-footer {{
            margin-top: 1.2rem;
            padding: 10px 12px;
            background: #FFFFFF;
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            font-size: 0.78rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def load_filter_metadata(db_path: str) -> dict:
    """Query distinct agencies, complaint types, and date bounds from SQLite."""
    conn = sqlite3.connect(db_path)
    try:
        agencies = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT COALESCE(agency, 'UNKNOWN') FROM requests ORDER BY 1"
            ).fetchall()
        ]
        complaint_types = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT COALESCE(complaint_type, 'UNKNOWN') FROM requests ORDER BY 1"
            ).fetchall()
        ]
        min_date, max_date = conn.execute(
            "SELECT MIN(date(created_date)), MAX(date(created_date)) FROM requests WHERE created_date IS NOT NULL"
        ).fetchone()
    finally:
        conn.close()

    return {
        "agencies": agencies,
        "complaint_types": complaint_types,
        "min_date": pd.to_datetime(min_date).date(),
        "max_date": pd.to_datetime(max_date).date(),
    }


def _build_where_clause(
    start_date: str,
    end_date: str,
    agencies: tuple[str, ...],
    complaint_types: tuple[str, ...],
) -> tuple[str, list]:
    """Build a parameterized SQL WHERE clause for the active dashboard filters."""
    clauses = ["created_date >= ?", "created_date <= ?"]
    params: list = [f"{start_date} 00:00:00", f"{end_date} 23:59:59"]

    if agencies:
        placeholders = ",".join("?" for _ in agencies)
        clauses.append(f"COALESCE(agency, 'UNKNOWN') IN ({placeholders})")
        params.extend(agencies)

    if complaint_types:
        placeholders = ",".join("?" for _ in complaint_types)
        clauses.append(f"COALESCE(complaint_type, 'UNKNOWN') IN ({placeholders})")
        params.extend(complaint_types)

    return "WHERE " + " AND ".join(clauses), params


def _extract_disposition_cte(sql_dir: Path) -> str:
    """Reuse the SQL CASE disposition definition from sql/analysis.sql."""
    queries = parse_named_queries(sql_dir / "analysis.sql")
    disp_sql = queries["disposition_by_agency"]
    start = disp_sql.index("CASE")
    end = disp_sql.index("END AS disposition_category") + len("END AS disposition_category")
    return disp_sql[start:end]


@st.cache_data(show_spinner=False)
def query_dashboard_data(
    db_path: str,
    sql_dir: str,
    start_date: str,
    end_date: str,
    agencies: tuple[str, ...],
    complaint_types: tuple[str, ...],
    quantiles: tuple[float, ...],
) -> dict:
    """Fetch filtered KPIs, agency resolution, grouped dispositions, and trends from SQLite."""
    where_sql, params = _build_where_clause(start_date, end_date, agencies, complaint_types)
    disp_case_sql = _extract_disposition_cte(Path(sql_dir))

    conn = sqlite3.connect(db_path)
    try:
        base_df = pd.read_sql_query(
            f"""
            SELECT
                COALESCE(agency, 'UNKNOWN') AS agency,
                COALESCE(complaint_type, 'UNKNOWN') AS complaint_type,
                created_date,
                closed_date,
                status,
                {disp_case_sql}
            FROM requests
            {where_sql}
            """,
            conn,
            params=params,
        )
    finally:
        conn.close()

    total_cases = len(base_df)
    if total_cases == 0:
        return {
            "kpis": {"total_cases": 0, "median_hours": None, "p90_hours": None, "open_backlog": 0},
            "agency_df": pd.DataFrame(),
            "disposition_df": pd.DataFrame(),
            "agency_disp_df": pd.DataFrame(),
            "weekly_df": pd.DataFrame(),
            "daily_df": pd.DataFrame(),
        }

    created_ts = pd.to_datetime(base_df["created_date"], errors="coerce")
    closed_ts = pd.to_datetime(base_df["closed_date"], errors="coerce")
    base_df["resolution_hours"] = (closed_ts - created_ts).dt.total_seconds() / 3600.0

    valid_closed = base_df[
        base_df["resolution_hours"].notna() & (base_df["resolution_hours"] >= 0)
    ].copy()
    is_open = (base_df["status"].fillna("").str.lower() != "closed") & base_df["closed_date"].isna()
    base_df["is_open"] = is_open

    q50 = quantiles[0] if len(quantiles) > 0 else 0.50
    q90 = quantiles[1] if len(quantiles) > 1 else 0.90

    median_hours = float(valid_closed["resolution_hours"].quantile(q50)) if not valid_closed.empty else None
    p90_hours = float(valid_closed["resolution_hours"].quantile(q90)) if not valid_closed.empty else None
    open_backlog = int(is_open.sum())

    agency_vol = (
        base_df.groupby("agency", as_index=False)
        .agg(total_requests=("agency", "count"), open_backlog=("is_open", "sum"))
    )
    if not valid_closed.empty:
        agency_res = (
            valid_closed.groupby("agency")["resolution_hours"]
            .agg(
                valid_closed_cases="count",
                median_resolution_hours=lambda s: round(float(s.quantile(q50)), 2),
                p90_resolution_hours=lambda s: round(float(s.quantile(q90)), 2),
            )
            .reset_index()
        )
        agency_df = agency_vol.merge(agency_res, on="agency", how="left")
    else:
        agency_df = agency_vol.assign(
            valid_closed_cases=0, median_resolution_hours=None, p90_resolution_hours=None
        )
    agency_df = agency_df.sort_values("total_requests", ascending=False).reset_index(drop=True)

    # Full 8-category disposition table.
    disposition_df = (
        base_df.groupby("disposition_category", as_index=False)
        .size()
        .rename(columns={"size": "case_count"})
        .sort_values("case_count", ascending=False)
        .reset_index(drop=True)
    )
    disposition_df["pct_of_total"] = (disposition_df["case_count"] * 100.0 / total_cases).round(2)

    # Roll up into 3 high-level outcome pillars for the grouped bar chart matching reference.
    def _pillar(cat: str) -> str:
        if cat in ("no_violation_or_condition_resolved", "repaired_cleaned_or_collected"):
            return "Resolved / No Violation"
        if cat in ("pending_or_in_review", "follow_up_or_warning_issued"):
            return "Pending / Follow-Up"
        return "Action / Unable / Other"

    base_df["outcome_pillar"] = base_df["disposition_category"].map(_pillar)
    top6_agencies = agency_df["agency"].head(6).tolist()
    agency_disp_df = (
        base_df[base_df["agency"].isin(top6_agencies)]
        .groupby(["agency", "outcome_pillar"], as_index=False)
        .size()
        .rename(columns={"size": "case_count"})
    )

    # Weekly & daily trends with point-in-time open backlog.
    base_df["week_start"] = (
        created_ts - pd.to_timedelta(created_ts.dt.day_of_week, unit="D")
    ).dt.strftime("%Y-%m-%d")
    base_df["day_date"] = created_ts.dt.strftime("%Y-%m-%d")

    weekly_rows = []
    for week_start, grp_created in base_df.groupby("week_start"):
        week_end_ts = pd.to_datetime(week_start) + pd.Timedelta(days=6, hours=23, minutes=59, seconds=59)
        backlog_cnt = int(
            (
                (created_ts <= week_end_ts)
                & (
                    ((closed_ts.isna()) & (base_df["status"].fillna("").str.lower() != "closed"))
                    | (closed_ts > week_end_ts)
                )
            ).sum()
        )
        weekly_rows.append(
            {
                "week_start": week_start,
                "created_count": len(grp_created),
                "open_backlog": backlog_cnt,
            }
        )
    weekly_df = pd.DataFrame(weekly_rows).sort_values("week_start").reset_index(drop=True)

    daily_rows = []
    for day_str, grp_day in base_df.groupby("day_date"):
        day_end_ts = pd.to_datetime(day_str) + pd.Timedelta(hours=23, minutes=59, seconds=59)
        backlog_cnt = int(
            (
                (created_ts <= day_end_ts)
                & (
                    ((closed_ts.isna()) & (base_df["status"].fillna("").str.lower() != "closed"))
                    | (closed_ts > day_end_ts)
                )
            ).sum()
        )
        daily_rows.append(
            {
                "day_date": day_str,
                "created_count": len(grp_day),
                "open_backlog": backlog_cnt,
            }
        )
    daily_df = pd.DataFrame(daily_rows).sort_values("day_date").reset_index(drop=True)

    return {
        "kpis": {
            "total_cases": total_cases,
            "median_hours": median_hours,
            "p90_hours": p90_hours,
            "open_backlog": open_backlog,
        },
        "agency_df": agency_df,
        "disposition_df": disposition_df,
        "agency_disp_df": agency_disp_df,
        "weekly_df": weekly_df,
        "daily_df": daily_df,
    }


@st.cache_data(show_spinner=False)
def query_duplicates_view(
    db_path: str,
    processed_dir: str,
    start_date: str,
    end_date: str,
    agencies: tuple[str, ...],
    complaint_types: tuple[str, ...],
) -> dict:
    """Load filtered duplicate pairs from SQLite and sensitivity results from processed CSV."""
    sensitivity_path = Path(processed_dir) / "duplicate_sensitivity.csv"
    sensitivity_df = pd.read_csv(sensitivity_path) if sensitivity_path.exists() else pd.DataFrame()

    clauses = ["created_date_1 >= ?", "created_date_1 <= ?"]
    params: list = [f"{start_date} 00:00:00", f"{end_date} 23:59:59"]

    if agencies:
        placeholders = ",".join("?" for _ in agencies)
        clauses.append(f"COALESCE(agency, 'UNKNOWN') IN ({placeholders})")
        params.extend(agencies)
    if complaint_types:
        placeholders = ",".join("?" for _ in complaint_types)
        clauses.append(f"COALESCE(complaint_type, 'UNKNOWN') IN ({placeholders})")
        params.extend(complaint_types)

    where_sql = "WHERE " + " AND ".join(clauses)
    conn = sqlite3.connect(db_path)
    try:
        top_types = pd.read_sql_query(
            f"""
            SELECT
                complaint_type,
                agency,
                COUNT(*) AS flagged_pairs,
                COUNT(DISTINCT duplicate_group_id) AS duplicate_groups
            FROM duplicate_pairs
            {where_sql}
            GROUP BY complaint_type, agency
            ORDER BY flagged_pairs DESC
            LIMIT 12
            """,
            conn,
            params=params,
        )
        sample_pairs = pd.read_sql_query(
            f"""
            SELECT
                duplicate_group_id,
                unique_key_1,
                unique_key_2,
                agency,
                complaint_type,
                descriptor_1,
                created_date_1,
                time_diff_hours,
                distance_meters,
                incident_address_1,
                incident_address_2,
                borough
            FROM duplicate_pairs
            {where_sql}
            ORDER BY created_date_1 DESC
            LIMIT 100
            """,
            conn,
            params=params,
        )
        totals_row = conn.execute(
            f"SELECT COUNT(*), COUNT(DISTINCT duplicate_group_id) FROM duplicate_pairs {where_sql}",
            params,
        ).fetchone()
    finally:
        conn.close()

    return {
        "sensitivity_df": sensitivity_df,
        "top_types": top_types,
        "sample_pairs": sample_pairs,
        "filtered_pairs": int(totals_row[0]) if totals_row else 0,
        "filtered_groups": int(totals_row[1]) if totals_row else 0,
    }


def _format_compact(val: int) -> str:
    """Format large integers cleanly like 150.00K in the reference KPI cards."""
    if val >= 1_000:
        return f"{val / 1_000:.2f}K"
    return f"{val:,}"


def render_kpi_row(kpis: dict) -> None:
    """Render the 3 reference-style KPI cards with pill badges and subtle card menus."""
    total = kpis["total_cases"]
    median_h = kpis["median_hours"]
    p90_h = kpis["p90_hours"]
    backlog = kpis["open_backlog"]
    backlog_pct = (backlog * 100.0 / total) if total else 0.0
    closed_pct = 100.0 - backlog_pct if total else 0.0

    col1, col2, col3 = st.columns(3, gap="medium")
    with col1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-title">Total Service Requests</span>
                    <span class="dots-btn">&middot;&middot;&middot;</span>
                </div>
                <div class="kpi-main">
                    <span class="kpi-value">{_format_compact(total)}</span>
                    <span class="pill-mint">{closed_pct:.1f}% closed</span>
                </div>
                <div class="kpi-sub">{total:,} cases in filter</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col2:
        med_str = f"{median_h:.2f}h" if median_h is not None else "N/A"
        p90_str = f"P90: {p90_h:.1f}h" if p90_h is not None else "No closed"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-title">Median Resolution Time</span>
                    <span class="dots-btn">&middot;&middot;&middot;</span>
                </div>
                <div class="kpi-main">
                    <span class="kpi-value">{med_str}</span>
                    <span class="pill-mint">{p90_str}</span>
                </div>
                <div class="kpi-sub">valid closed cases (hrs)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col3:
        pill_cls = "pill-rose" if backlog_pct > 20 else "pill-mint"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-title">Open Backlog</span>
                    <span class="dots-btn">&middot;&middot;&middot;</span>
                </div>
                <div class="kpi-main">
                    <span class="kpi-value">{_format_compact(backlog)}</span>
                    <span class="{pill_cls}">{backlog_pct:.1f}%</span>
                </div>
                <div class="kpi-sub">{backlog:,} unresolved requests</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_agency_pill_card(agency_df: pd.DataFrame) -> None:
    """Render ranked agency pill bars styled directly after 'Sales by Country' in the reference."""
    with st.container(border=True):
        st.markdown(
            '<div class="card-head-row">'
            '<span class="card-title">Resolution Time by Agency</span>'
            '<span class="dots-btn">&middot;&middot;&middot;</span>'
            "</div>",
            unsafe_allow_html=True,
        )
        top_df = agency_df.dropna(subset=["median_resolution_hours"]).head(6).copy()
        if top_df.empty:
            st.info("No valid closed cases in this filter selection.")
            return

        max_p90 = max(float(top_df["p90_resolution_hours"].max()), 1.0)
        bar_styles = [
            ("linear-gradient(90deg,#4DA3FF,#5B7CFA)", "#5B7CFA"),
            ("linear-gradient(90deg,#A78BFA,#8B5CF6)", "#8B5CF6"),
            ("linear-gradient(90deg,#2DD4BF,#14B8A6)", "#14B8A6"),
            ("linear-gradient(90deg,#5B7CFA,#4338CA)", "#4338CA"),
            ("repeating-linear-gradient(135deg,#FFA45B,#FFA45B 6px,#FFB980 6px,#FFB980 12px)", "#EA580C"),
            ("linear-gradient(90deg,#60A5FA,#3B82F6)", "#3B82F6"),
        ]

        rows_html = []
        for idx, row in enumerate(top_df.itertuples(index=False)):
            grad, badge_col = bar_styles[idx % len(bar_styles)]
            med = float(row.median_resolution_hours)
            p90 = float(row.p90_resolution_hours)
            # Scale pill width proportionally to P90 resolution time (clamped to 6%-96%).
            width_pct = max(6.0, min(96.0, (p90 / max_p90) * 95.0))
            delta_cls = "agency-delta-warn" if med > 24.0 else "agency-delta-pos"
            short_code = str(row.agency)[:3]

            rows_html.append(
                f'<div class="agency-row">'
                f'<div class="agency-row-top">'
                f'<span class="agency-name">'
                f'<span class="agency-badge" style="background:{badge_col};">{short_code}</span>'
                f"{row.agency}"
                f"</span>"
                f'<span><span class="agency-metric">{med:.1f}h med</span>'
                f'<span class="{delta_cls}">(P90 {p90:.0f}h)</span></span>'
                f"</div>"
                f'<div class="bar-track">'
                f'<div class="bar-fill" style="width:{width_pct:.1f}%;background:{grad};"></div>'
                f'<div class="bar-tick" style="background:{badge_col};"></div>'
                f"</div>"
                f"</div>"
            )

        st.markdown("".join(rows_html), unsafe_allow_html=True)


def render_grouped_disposition_card(
    agency_disp_df: pd.DataFrame, disposition_df: pd.DataFrame
) -> None:
    """Render 3-series rounded grouped bars matching 'Growth analysis' + full 8-category expander."""
    with st.container(border=True):
        st.markdown(
            '<div class="card-head-row">'
            '<span class="card-title">Case Disposition Analysis</span>'
            '<span class="dots-btn">&middot;&middot;&middot;</span>'
            "</div>",
            unsafe_allow_html=True,
        )
        if agency_disp_df.empty:
            st.info("No cases match the selected filters.")
            return

        pillars = [
            ("Resolved / No Violation", PALETTE["blue"]),
            ("Pending / Follow-Up", PALETTE["orange"]),
            ("Action / Unable / Other", PALETTE["teal"]),
        ]
        agencies_order = (
            agency_disp_df.groupby("agency")["case_count"]
            .sum()
            .sort_values(ascending=False)
            .index.tolist()
        )

        fig = go.Figure()
        for pillar_name, color in pillars:
            sub = (
                agency_disp_df[agency_disp_df["outcome_pillar"] == pillar_name]
                .set_index("agency")["case_count"]
                .reindex(agencies_order, fill_value=0)
            )
            fig.add_trace(
                go.Bar(
                    x=agencies_order,
                    y=sub.values,
                    name=pillar_name,
                    marker=dict(color=color, cornerradius=8),
                    hovertemplate="%{x}<br>" + pillar_name + ": %{y:,}<extra></extra>",
                )
            )

        fig.update_layout(
            barmode="group",
            bargap=0.28,
            bargroupgap=0.14,
            height=295,
            margin=dict(l=8, r=8, t=26, b=8),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1,
                font=dict(size=11),
            ),
            xaxis=dict(title="", showgrid=False),
            yaxis=dict(title="", gridcolor="#F1F3F7", zeroline=False),
        )
        st.plotly_chart(fig, width="stretch")

        with st.expander("View all 8 keyword disposition categories (incl. 'other')"):
            st.dataframe(disposition_df, width="stretch", hide_index=True)


def render_split_trend_card(weekly_df: pd.DataFrame, daily_df: pd.DataFrame) -> None:
    """Render the wide split-panel dual area trend matching the reference bottom card."""
    with st.container(border=True):
        head_l, head_r = st.columns([4, 1])
        with head_l:
            st.markdown(
                '<div class="card-title">Created Volume and Open Backlog Trend</div>',
                unsafe_allow_html=True,
            )
        with head_r:
            granularity = st.radio(
                "Granularity",
                options=["Weekly", "Daily"],
                horizontal=True,
                label_visibility="collapsed",
            )

        df = weekly_df if granularity == "Weekly" else daily_df
        x_col = "week_start" if granularity == "Weekly" else "day_date"

        if df.empty:
            st.info("No trend points available for the selected filters.")
            return

        total_created = int(df["created_count"].sum())
        latest_backlog = int(df["open_backlog"].iloc[-1])
        st.markdown(
            f"""
            <div class="split-stats-box">
                <div class="split-stat-cell">
                    <div class="split-stat-label">Created Requests ({granularity})</div>
                    <div class="split-stat-val">{total_created:,}</div>
                </div>
                <div class="split-stat-cell">
                    <div class="split-stat-label">Latest Open Backlog</div>
                    <div class="split-stat-val">{latest_backlog:,}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.04)
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df["created_count"],
                name="Created Volume",
                mode="lines+markers",
                line=dict(color=PALETTE["blue"], width=2),
                marker=dict(size=5, color="#111827"),
                fill="tozeroy",
                fillcolor="rgba(91, 124, 250, 0.14)",
                hovertemplate="%{x}<br>Created: %{y:,}<extra></extra>",
            ),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df["open_backlog"],
                name="Open Backlog",
                mode="lines",
                line=dict(color="#D99148", width=2),
                fill="tozeroy",
                fillcolor="rgba(255, 164, 91, 0.16)",
                hovertemplate="%{x}<br>Backlog: %{y:,}<extra></extra>",
            ),
            row=1,
            col=2,
        )
        fig.update_layout(
            height=225,
            showlegend=False,
            margin=dict(l=8, r=8, t=8, b=8),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            hovermode="x unified",
        )
        fig.update_xaxes(type="category", showgrid=False, tickfont=dict(size=10))
        fig.update_yaxes(gridcolor="#F1F3F7", zeroline=False, tickfont=dict(size=10))
        st.plotly_chart(fig, width="stretch")


def render_duplicates_section(cfg: ProjectConfig, dup_data: dict) -> None:
    """Render duplicate detection counts, sensitivity grid, precision status, and sample pairs."""
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        st.metric("Filtered Flagged Pairs", f"{dup_data['filtered_pairs']:,}")
    with c2:
        st.metric("Filtered Duplicate Groups", f"{dup_data['filtered_groups']:,}")
    with c3:
        if cfg.duplicate_review_csv.exists():
            eval_metrics = evaluate_review_csv(cfg.duplicate_review_csv)
            if eval_metrics["precision"] is None:
                st.metric("Measured Precision", "Pending labels", f"0/{eval_metrics['total_sample_rows']} reviewed")
            else:
                st.metric(
                    "Measured Precision",
                    f"{eval_metrics['precision'] * 100:.1f}%",
                    f"{eval_metrics['true_positives']}/{eval_metrics['labeled_rows']} true",
                )
        else:
            st.metric("Measured Precision", "No review CSV")

    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(border=True):
            st.markdown('<div class="card-title">Threshold Sensitivity Comparison</div>', unsafe_allow_html=True)
            sens_df = dup_data["sensitivity_df"]
            if not sens_df.empty:
                st.dataframe(sens_df, width="stretch", hide_index=True)
            else:
                st.info("Run `python -m src.duplicates` to populate sensitivity metrics.")

    with right:
        with st.container(border=True):
            st.markdown('<div class="card-title">Top Flagged Complaint Types</div>', unsafe_allow_html=True)
            top_df = dup_data["top_types"]
            if not top_df.empty:
                fig = px.bar(
                    top_df.head(10).sort_values("flagged_pairs"),
                    x="flagged_pairs",
                    y="complaint_type",
                    orientation="h",
                    color_discrete_sequence=[PALETTE["teal"]],
                )
                fig.update_layout(
                    height=260,
                    margin=dict(l=8, r=8, t=8, b=8),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title="Flagged Pairs", gridcolor="#F1F3F7"),
                    yaxis=dict(title=""),
                )
                st.plotly_chart(fig, width="stretch")
            else:
                st.info("No duplicate pairs match the selected filters.")

    with st.container(border=True):
        st.markdown('<div class="card-title">Flagged Pairs Sample (Latest 100 matching filters)</div>', unsafe_allow_html=True)
        st.dataframe(dup_data["sample_pairs"], width="stretch", hide_index=True)


def main() -> None:
    """Entrypoint for the Streamlit NYC 311 analytics dashboard."""
    st.set_page_config(
        page_title="NYC 311 Workspace · Case & Duplicate Analytics",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()
    cfg = load_config()

    if not cfg.db_path.exists():
        st.error(f"SQLite database not found at `{cfg.db_path}`. Run `python -m src.load` first.")
        st.stop()

    meta = load_filter_metadata(str(cfg.db_path))

    with st.sidebar:
        st.markdown("### ▲ NYC 311 BI")
        st.caption("Service Request Analytics")
        page = st.radio(
            "Workspace",
            options=["Overview Dashboard", "Duplicates & Precision"],
            index=0,
        )
        st.divider()
        st.markdown("**Filters**")
        date_range = st.date_input(
            "Created Date Range",
            value=(meta["min_date"], meta["max_date"]),
            min_value=meta["min_date"],
            max_value=meta["max_date"],
        )
        selected_agencies = st.multiselect(
            "Agency",
            options=meta["agencies"],
            default=[],
            placeholder="All agencies",
        )
        selected_complaints = st.multiselect(
            "Complaint Type",
            options=meta["complaint_types"],
            default=[],
            placeholder="All complaint types",
        )
        st.markdown(
            f"""
            <div class="sidebar-footer">
                <strong>NYC Open Data · erm2-nwe9</strong><br/>
                <span style="color:#6B7280;">Rule: &le; {cfg.time_window_hours:g}h &middot; &le; {cfg.max_distance_meters:g}m &middot; round={cfg.coord_decimals}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = date_range[0], date_range[1]
    else:
        start_d = end_d = date_range[0] if isinstance(date_range, tuple) else date_range

    start_str = start_d.strftime("%Y-%m-%d")
    end_str = end_d.strftime("%Y-%m-%d")
    agency_tuple = tuple(selected_agencies)
    complaint_tuple = tuple(selected_complaints)

    st.markdown(
        f"""
        <div class="top-breadcrumb">
            <div class="crumb-text">Workspace &nbsp;/&nbsp; <strong>NYC 311 Service Requests Dashboard</strong></div>
            <div class="trial-badge">Window: <span>{start_str} to {end_str}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if page == "Overview Dashboard":
        data = query_dashboard_data(
            str(cfg.db_path),
            str(cfg.sql_dir),
            start_str,
            end_str,
            agency_tuple,
            complaint_tuple,
            cfg.quantiles,
        )
        render_kpi_row(data["kpis"])
        st.write("")
        left_col, right_col = st.columns([0.44, 0.56], gap="medium")
        with left_col:
            render_agency_pill_card(data["agency_df"])
        with right_col:
            render_grouped_disposition_card(data["agency_disp_df"], data["disposition_df"])
        render_split_trend_card(data["weekly_df"], data["daily_df"])
    else:
        dup_data = query_duplicates_view(
            str(cfg.db_path),
            str(cfg.processed_dir),
            start_str,
            end_str,
            agency_tuple,
            complaint_tuple,
        )
        render_duplicates_section(cfg, dup_data)


if __name__ == "__main__":
    main()
