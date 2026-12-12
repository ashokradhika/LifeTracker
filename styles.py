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

/* Sidebar surface */
[data-testid="stSidebar"] {{
    background: radial-gradient(120% 40% at 0% 0%, rgba(99,102,241,.16), transparent 60%),
                radial-gradient(90% 30% at 100% 100%, rgba(16,185,129,.10), transparent 60%),
                linear-gradient(180deg, #0B1222 0%, #0D162B 100%);
    border-right: 1px solid {BORDER};
}}

/* Sidebar brand: logo mark + two-tone wordmark */
.brand {{display: flex; align-items: center; gap: 13px; padding: 4px 2px 16px; margin-bottom: 4px;
         border-bottom: 1px solid rgba(148,163,184,.14);}}
.brand-mark {{position: relative; flex: none; width: 46px; height: 46px; border-radius: 14px; display: grid;
              place-items: center; background: linear-gradient(135deg, {INDIGO} 0%, #4F46E5 45%, {EMERALD} 100%);
              box-shadow: 0 10px 24px -8px rgba(99,102,241,.75), inset 0 1px 0 rgba(255,255,255,.25);}}
.brand-mark::after {{content: ""; position: absolute; inset: 0; border-radius: inherit;
                     background: linear-gradient(180deg, rgba(255,255,255,.18), transparent 55%);}}
.brand-mark::before {{content: ""; position: relative; z-index: 1; width: 26px; height: 26px; background: center / contain no-repeat url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'><path d='M3 17l5.5-5.5 4 4L21 7'/><path d='M15 7h6v6'/></svg>");}}
.brand-name {{font-weight: 800; font-size: 1.28rem; letter-spacing: -.02em; line-height: 1.1; color: #F8FAFC;}}
.brand-name span {{background: linear-gradient(90deg, #818CF8, #34D399); -webkit-background-clip: text;
                   background-clip: text; color: transparent;}}
.brand-sub {{color: {MUTED}; font-size: .74rem; font-weight: 500; letter-spacing: .04em; margin-top: 3px;}}

/* Sidebar section labels */
.side-label {{display: flex; align-items: center; gap: 8px; color: {MUTED}; font-size: .68rem; font-weight: 700;
              letter-spacing: .12em; text-transform: uppercase; margin: 6px 0 -6px;}}
.side-label::after {{content: ""; flex: 1; height: 1px; background: rgba(148,163,184,.14);}}

/* Sidebar expanders as cards */
[data-testid="stSidebar"] [data-testid="stExpander"] details {{
    background: rgba(30,41,59,.55); border: 1px solid {BORDER}; border-radius: 12px;
}}
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover {{color: #A5B4FC;}}

/* Sidebar privacy footer */
.side-note {{display: flex; gap: 10px; align-items: flex-start; margin-top: 8px; padding: 11px 12px;
             background: rgba(16,185,129,.07); border: 1px solid rgba(16,185,129,.25); border-radius: 12px;}}
.side-note-icon {{flex: none; width: 16px; height: 16px; margin-top: 1px; background: center / contain no-repeat url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2334D399' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'><rect x='4' y='11' width='16' height='10' rx='2'/><path d='M8 11V7a4 4 0 0 1 8 0v4'/></svg>");}}
.side-note-title {{color: #E2E8F0; font-size: .8rem; font-weight: 600;}}
.side-note-text {{color: {MUTED}; font-size: .74rem; line-height: 1.4;}}
.side-note code {{background: rgba(148,163,184,.14); color: #E2E8F0; padding: 0 4px; border-radius: 4px;
                  font-size: .72rem;}}
</style>
"""


def inject_css() -> None:
    """Add the CSS above to the page. Call once, near the top of app.py."""
    st.markdown(CSS, unsafe_allow_html=True)


BRAND_HTML = (
    '<div class="brand"><div class="brand-mark"></div>'
    '<div><div class="brand-name">Wealth <span>Tracker</span></div>'
    '<div class="brand-sub">Personal finance dashboard</div></div></div>'
)


def sidebar_brand() -> None:
    """The logo and app name at the top of the sidebar."""
    st.html(BRAND_HTML)


def sidebar_label(text: str) -> None:
    """A small uppercase section heading with a divider line, for grouping sidebar controls."""
    st.html(f'<div class="side-label">{text}</div>')


def sidebar_note(folder: str) -> None:
    """The privacy note at the bottom of the sidebar."""
    st.html(
        '<div class="side-note">'
        '<div class="side-note-icon"></div>'
        '<div><div class="side-note-title">Private &amp; local</div>'
        f'<div class="side-note-text">Saved on this computer in the <code>{folder}/</code> folder.</div></div></div>'
    )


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
