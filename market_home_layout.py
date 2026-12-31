"""Market Desk layout styles and Home sector charts."""

import plotly.graph_objects as go
import streamlit as st


def market_home_styles():
    st.html("""
        <style>
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_home) {
            background: #F5F7FA;
        }
        :root { --market-header-height: 4rem; }
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_header) {
            --market-page-inset: clamp(1rem, 4vw, 3rem);
            --market-sidebar-width: 17rem;
        }
        [data-testid="stMainBlockContainer"]:has(.st-key-market_desk_header) {
            padding: calc(var(--market-header-height) + 1rem) var(--market-page-inset) 5rem;
        }
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_header) [data-testid="stHeader"] {
            color: #F4F7FD;
            background: transparent;
            pointer-events: none;
        }
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_header) [data-testid="stToolbar"],
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_header) [data-testid="stToolbar"] * {
            pointer-events: none;
        }
        [data-testid="stAppViewContainer"]:has(.st-key-market_desk_header) [data-testid="stToolbar"] button {
            color: inherit;
            pointer-events: auto;
        }
        [data-testid="stLayoutWrapper"]:has(> .st-key-market_desk_header) {
            position: fixed;
            inset: 0 0 auto;
            width: auto;
            z-index: 2;
        }
        .st-key-market_desk_header {
            min-height: var(--market-header-height);
            padding-inline: var(--market-page-inset);
            gap: 0.8rem;
            flex-wrap: nowrap;
            background: #14243D;
            color: #F4F7FD;
        }
        .st-key-market_desk_header > [data-testid="stLayoutWrapper"]:has(.st-key-market_menu_open),
        .st-key-market_desk_header > :is(.st-key-market_sidebar_show, :has(.market-brand)) {
            flex: 0 0 auto;
            width: max-content;
        }
        .st-key-market_desk_header button {
            border-color: #8A9AB4;
            color: #F4F7FD;
            background: transparent;
        }
        .st-key-market_desk_header button:hover,
        .st-key-market_desk_header button:focus-visible {
            color: #FFFFFF;
            background: #253A58;
            border-color: #B7CAE6;
        }
        .market-brand {
            display: flex;
            align-items: baseline;
            gap: 0.65rem;
            white-space: nowrap;
        }
        .market-brand > :first-child {
            color: inherit;
            font-size: 1.2rem;
            font-weight: 650;
            line-height: 1.25;
            margin: 0;
            padding: 0;
        }
        .market-brand-subtitle {
            color: #C5D1E3;
            font-size: 0.82rem;
        }
        .st-key-market_desk_home {
            color: #172840;
        }
        .st-key-market_desk_home :is(h1, h2, h3, h4) {
            color: #172840;
            letter-spacing: -0.015em;
        }
        .st-key-market_desk_home h1 { font-size: 1.75rem; line-height: 1.2; }
        .st-key-market_desk_home h3 { font-size: 1.15rem; line-height: 1.25; }
        .st-key-market_desk_home h4 { font-size: 1.05rem; line-height: 1.25; }
        .st-key-market_desk_home [data-testid="stMarkdownContainer"] p { font-size: 0.92rem; }
        .st-key-market_desk_home [data-testid="stCaptionContainer"] p {
            color: #52637A;
            font-size: 0.81rem;
        }
        .st-key-market_desk_home :is([data-testid="stMetricValue"], [data-testid="stMetricLabel"]) {
            color: #172840;
        }
        .st-key-market_desk_home [data-testid="stMetricValue"] {
            font-size: 1.15rem;
            line-height: 1.2;
            font-variant-numeric: tabular-nums;
        }
        .st-key-home_actions [data-testid="stBaseButton-primary"] {
            color: #FFFFFF;
            background-color: #174675;
            border-color: #174675;
        }
        .st-key-home_actions [data-testid="stBaseButton-primary"]:hover {
            background-color: #102F50;
            border-color: #102F50;
        }
        .st-key-market_desk_home [class*="st-key-home_setup_card_"],
        .st-key-market_desk_home .st-key-home_sector_panel {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 0.65rem;
            padding: 0.8rem 1rem;
            gap: 0.45rem;
        }
        .st-key-market_desk_home [class*="st-key-home_setup_title_"],
        .st-key-market_desk_home [class*="st-key-home_setup_levels_"],
        .st-key-market_desk_home [class*="st-key-home_setup_details_"] {
            gap: 0.55rem 1rem;
        }
        .st-key-market_desk_home [class*="st-key-home_setup_title_"] :is(h4, p) { margin: 0; }
        .st-key-market_desk_home [class*="st-key-home_setup_levels_"] [data-testid="stMetricValue"] {
            font-size: 1.24rem;
            font-weight: 650;
        }
        .st-key-market_desk_home [class*="st-key-home_setup_details_"] [data-testid="stMetricValue"] {
            font-size: 1.05rem;
        }
        .st-key-market_desk_home [class*="st-key-home_setup_details_"] [data-testid="stMetricLabel"] p {
            font-size: 0.81rem;
        }
        [data-testid="stDialog"]:has(.st-key-market_desk_drawer_links) {
            top: var(--market-header-height);
            height: calc(100dvh - var(--market-header-height));
            background: rgb(20 36 61 / 46%);
        }
        [data-testid="stDialog"] > :has(> [role="dialog"] .st-key-market_desk_drawer_links) {
            max-width: calc(100vw - 1.5rem);
        }
        [role="dialog"]:has(.st-key-market_desk_drawer_links) {
            color: #172840;
            background: #FFFFFF;
        }
        [role="dialog"]:has(.st-key-market_desk_drawer_links) > button[aria-label="Close"] {
            min-width: 2rem;
            min-height: 2rem;
            border: 1px solid #DCE5F0;
            border-radius: 0.45rem;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) { gap: 0.25rem; }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) details { border: 0; }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) summary { color: #172840; }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) summary p {
            font-weight: 700;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) summary::after {
            content: "";
            width: 0.35rem;
            height: 0.35rem;
            border: solid currentColor;
            border-width: 0 1px 1px 0;
            transform: rotate(-45deg);
            margin-inline-start: auto;
            flex: none;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) details[open] > summary::after { transform: rotate(45deg); }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) button {
            justify-content: flex-start;
            color: #334965;
            background: transparent;
            border: 0;
            min-height: 1.85rem;
            padding-block: 0.1rem;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) button > div { justify-content: flex-start; }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) button:hover {
            color: #174675;
            background: #F0F5FD;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) button[kind="primary"]:disabled {
            color: #1B4D9A;
            background: #E2EBFB;
            opacity: 1;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) [data-testid="stExpanderDetails"] {
            padding: 0.25rem 0.25rem 0.4rem 0.55rem;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) [data-testid="stExpanderDetails"] [data-testid="stVerticalBlock"] {
            gap: 0.1rem;
        }
        :is(.st-key-market_desk_drawer_links, .st-key-market_desk_sidebar_links) :has(> [data-testid="stToggle"]) {
            border-top: 1px solid #DCE5F0;
            padding-top: 0.8rem;
        }
        [data-testid="stLayoutWrapper"]:has(> .st-key-market_desk_sidebar),
        .st-key-market_sidebar_show {
            display: none;
        }
        @media (min-width: 1024px) {
            [data-testid="stLayoutWrapper"]:has(> .st-key-market_desk_header) {
                inset-inline: 1.5rem;
            }
            .st-key-market_desk_header {
                border-radius: 0 0 0.5rem 0.5rem;
            }
            .st-key-market_desk_header > [data-testid="stLayoutWrapper"]:has(.st-key-market_menu_open) {
                display: none;
            }
            .st-key-market_sidebar_show { display: block; }
            [data-testid="stMainBlockContainer"]:has(.st-key-market_desk_sidebar) {
                padding-inline-start: calc(var(--market-sidebar-width) + var(--market-page-inset));
            }
            [data-testid="stLayoutWrapper"]:has(> .st-key-market_desk_sidebar) {
                display: block;
                position: fixed;
                inset: var(--market-header-height) auto 0 0;
                width: var(--market-sidebar-width);
                overflow-y: auto;
                overscroll-behavior-y: contain;
                border-right: 1px solid #DCE5F0;
                background: #FFFFFF;
                z-index: 1;
            }
            .st-key-market_desk_sidebar { padding: 0.85rem; gap: 0.7rem; }
            .st-key-market_desk_sidebar_links :is(summary, button) [data-testid="stMarkdownContainer"] p {
                font-size: 0.975rem;
                line-height: 1.4;
            }
            .st-key-market_desk_sidebar_links summary { color: #183A64; }
            .st-key-market_desk_sidebar_links button:not(:disabled) { color: #174B87; }
            .st-key-market_desk_sidebar_links button[kind="primary"]:disabled {
                color: #124A9E;
                background: #D9E8FF;
            }
            .st-key-market_desk_sidebar .st-key-market_sidebar_hide button {
                min-height: 2rem;
                padding: 0.25rem 0.45rem;
            }
        }
        @media (max-width: 600px) {
            .market-brand-subtitle { display: none; }
            .st-key-market_desk_home [class*="st-key-home_setup_card_"],
            .st-key-market_desk_home .st-key-home_sector_panel { padding: 0.65rem; }
        }
        @media (max-width: 405px) {
            .st-key-market_desk_home [class*="st-key-home_setup_details_"] {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 0.4rem;
            }
            .st-key-market_desk_home [class*="st-key-home_setup_levels_"] [data-testid="stMetricValue"] {
                font-size: 1.05rem;
            }
        }
        </style>
    """)


def visible_sector_moves(summary, *, show_all):
    ordered = summary.sort_values("Average move (%)", ascending=False, kind="stable")
    if show_all:
        return ordered
    rising = ordered.loc[ordered["Direction"].eq("Green")].head(5)
    falling = ordered.loc[ordered["Direction"].eq("Red")].tail(5)
    movers = ordered.loc[ordered.index.isin(rising.index.union(falling.index))]
    return movers if not movers.empty else ordered.head(10)


def _short_sector_name(name):
    return {
        "Automobile and Auto Components": "Auto & Components",
        "Fast Moving Consumer Goods": "FMCG",
        "Oil Gas & Consumable Fuels": "Oil, Gas & Fuels",
        "Media Entertainment & Publication": "Media & Entertainment",
    }.get(name, name if len(name) <= 21 else f"{name[:19].rstrip()}…")


def sector_movers_chart(summary, visible):
    colors = {"Green": "#18734E", "Red": "#B1403A", "Flat": "#65758B"}
    full_moves = summary["Average move (%)"]
    moves = visible["Average move (%)"]
    limit = max(float(full_moves.abs().max()), 0.05)
    labels = {name: _short_sector_name(name) for name in visible["Sector"]}
    chart = go.Figure(go.Bar(
        x=moves,
        y=visible["Sector"],
        orientation="h",
        marker_color=[colors[direction] for direction in visible["Direction"]],
        customdata=list(zip(visible["Sector"], visible["Stocks"])),
        text=[f"{change:+.2f}%" for change in moves],
        textposition="outside",
        textfont={"color": "#283A50", "size": 11},
        cliponaxis=False,
        hovertemplate="<b>%{customdata[0]}</b><br>%{x:+.2f}% · %{customdata[1]} stocks<extra></extra>",
    ))
    chart.update_layout(
        height=max(140, 31 * len(visible) + 46),
        margin={"l": 8, "r": 10, "t": 8, "b": 29},
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        font={"color": "#283A50", "size": 11},
        bargap=0.48,
        clickmode="event+select",
        dragmode=False,
    )
    chart.update_xaxes(
        range=[-limit * 1.35, limit * 1.35], ticksuffix="%", showgrid=False,
        zeroline=True, zerolinecolor="#AAB7C8", zerolinewidth=1, nticks=5, fixedrange=True,
    )
    chart.update_yaxes(
        tickmode="array", tickvals=list(labels), ticktext=list(labels.values()),
        autorange="reversed", automargin=True, fixedrange=True,
    )
    return chart
