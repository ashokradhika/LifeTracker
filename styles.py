"""How the app looks: the custom CSS, the HTML for the KPI cards, and the shared chart styling."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from config import BORDER, CARD_BG, EMERALD, INDIGO, MUTED, SKY, SLATE_BG, TEXT


CSS = f"""
<style>
/* Hide Streamlit branding bits; keep the header (it holds the sidebar toggle) but make it transparent. */
footer {{visibility: hidden;}}
[data-testid="stDecoration"] {{display: none;}}
[data-testid="stHeader"] {{background: transparent;}}

/* Panels: st.container(border=True, key="panel_...") */
[class*="st-key-panel_"] {{
    background: {CARD_BG};
    border: 1px solid {BORDER} !important;
    border-radius: 12px;
    box-shadow: 0 1px 2px rgba(0,0,0,.25), 0 8px 24px -12px rgba(0,0,0,.45);
}}

/* KPI cards */
.kpi-card {{
    position: relative; overflow: hidden;
    background: linear-gradient(180deg, rgba(255,255,255,0.03), rgba(255,255,255,0)) , {CARD_BG};
    border: 1px solid {BORDER}; border-radius: 12px;
    padding: 18px 20px 16px; min-height: 158px;
    box-shadow: 0 1px 2px rgba(0,0,0,.25), 0 8px 24px -12px rgba(0,0,0,.45);
}}
.kpi-card::before {{
    content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--accent);
}}
.kpi-card::after {{
    content: ""; position: absolute; right: -40px; top: -40px; width: 140px; height: 140px; border-radius: 50%;
    background: radial-gradient(circle, var(--accent) 0%, transparent 70%); opacity: .12;
}}
.kpi-title {{color: {MUTED}; font-size: .78rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;}}
.kpi-value {{color: #F8FAFC; font-size: 1.9rem; font-weight: 700; letter-spacing: -.02em; margin: 6px 0 8px;}}
.kpi-row {{display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}}
.kpi-sub {{color: {MUTED}; font-size: .82rem;}}
.badge {{display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
         font-size: .78rem; font-weight: 600;}}
.badge-up {{background: rgba(16,185,129,.14); color: #34D399; border: 1px solid rgba(16,185,129,.35);}}
.badge-down {{background: rgba(244,63,94,.14); color: #FB7185; border: 1px solid rgba(244,63,94,.35);}}
.badge-flat {{background: rgba(148,163,184,.14); color: {MUTED}; border: 1px solid rgba(148,163,184,.3);}}
.progress {{height: 7px; background: rgba(148,163,184,.18); border-radius: 999px; overflow: hidden; margin: 10px 0 6px;}}
.progress > span {{display: block; height: 100%; border-radius: 999px;
                   background: linear-gradient(90deg, {INDIGO}, {SKY});}}

/* Small stat cards in the bills panel */
.stat {{background: {SLATE_BG}; border: 1px solid {BORDER}; border-left: 3px solid var(--accent);
         border-radius: 10px; padding: 10px 14px;}}
.stat-label {{color: {MUTED}; font-size: .72rem; font-weight: 600; letter-spacing: .05em; text-transform: uppercase;}}
.stat-value {{color: #F8FAFC; font-size: 1.25rem; font-weight: 700; margin-top: 2px;}}
.stat-sub {{color: {MUTED}; font-size: .78rem;}}

/* Sidebar brand */
.brand {{display: flex; align-items: center; gap: 12px; margin: 2px 0 6px;}}
.brand-mark {{width: 40px; height: 40px; border-radius: 11px; display: grid; place-items: center;
              background: linear-gradient(135deg, {INDIGO}, {EMERALD}); color: white; font-weight: 800;
              font-size: 1.15rem; box-shadow: 0 6px 18px -6px rgba(99,102,241,.7);}}
.brand-name {{font-weight: 700; font-size: 1.1rem; color: #F8FAFC; line-height: 1.2;}}
.brand-sub {{color: {MUTED}; font-size: .78rem;}}
</style>
"""


def inject_css() -> None:
    """Add the CSS above to the page. Call once, near the top of app.py."""
    st.markdown(CSS, unsafe_allow_html=True)


def money(x: float, decimals: int = 0) -> str:
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.{decimals}f}"


def badge(change: float, text: str) -> str:
    kind, arrow = ("badge-up", "▲") if change > 0 else ("badge-down", "▼") if change < 0 else ("badge-flat", "■")
    return f'<span class="badge {kind}">{arrow} {text}</span>'


def kpi_card(title: str, value: str, badge_html: str, sub: str, accent: str, extra: str = "") -> str:
    return (
        f'<div class="kpi-card" style="--accent:{accent}">'
        f'<div class="kpi-title">{title}</div><div class="kpi-value">{value}</div>'
        f'{extra}<div class="kpi-row">{badge_html}<span class="kpi-sub">{sub}</span></div></div>'
    )


def style_fig(fig: go.Figure, legend: bool = False) -> go.Figure:
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#CBD5E1", size=12),
        margin=dict(l=4, r=4, t=8, b=4),
        hoverlabel=dict(bgcolor=SLATE_BG, bordercolor=BORDER, font=dict(color=TEXT, family="Inter, sans-serif")),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None,
                    font=dict(color=MUTED)),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=BORDER, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor="rgba(148,163,184,0.12)", zeroline=False, tickfont=dict(color=MUTED))
    return fig


PLOT_CONFIG = {"displayModeBar": False}


def panel_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"**{title}**")
    if subtitle:
        st.caption(subtitle)
