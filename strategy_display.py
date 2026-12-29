"""Shared visual cues for strategy and paper-trade results."""
from math import isfinite
from numbers import Real

import pandas as pd
import streamlit as st

_COLORS = {
    "green": ("#dcfce7", "#166534"),
    "red": ("#fee2e2", "#991b1b"),
    "blue": ("#dbeafe", "#1e40af"),
    "orange": ("#fef3c7", "#92400e"),
    "gray": ("#f3f4f6", "#374151"),
}
_STATUS_COLORS = {
    value.casefold(): color
    for color, values in {
        "green": (
            "Buy", "Buy setup", "Top 10 Buy", "Bullish", "Bullish trend", "Up",
            "Inside buy range", "Target", "Target hit", "Target reached", "Confirmed",
            "Positive cue", "Levels available", "Next session open", "Current",
        ),
        "red": (
            "Sell", "Sell setup", "Sell / Exit", "Top 10 Sell", "Bearish", "Bearish watch", "Down",
            "Stop loss", "Stop loss hit", "Stop loss reached", "Invalidation reached",
            "Avoid", "Negative cue", "Missing",
        ),
        "blue": ("Inside sell range", "Hold", "Open", "Still open"),
        "orange": (
            "Wait", "Past buy range", "Past sell range", "Unconfirmed", "Stale", "Mixed cue",
            "Signal close estimate", "Awaiting next session", "Awaiting entry-day close",
            "Next-session open missing", "Missing exit data", "Earlier trade still open at entry",
            "No valid stop", "Budget below one share",
        ),
    }.items()
    for value in values
}
_STATUS_COLUMNS = {
    "Signal", "Side", "Status", "Crossover", "Weekly confirmation", "Weekly_Confirmation",
    "Weekly status", "Range status", "Exit type", "Exit reason", "Entry basis", "Plan", "Price status", "Move",
}


def _status_color(value):
    return _STATUS_COLORS.get(value.strip().casefold(), "gray") if isinstance(value, str) else "gray"


def _signed_color(value):
    if not isinstance(value, Real) or not isfinite(value) or value == 0:
        return "gray"
    return "green" if value > 0 else "red"


def _cell_style(color):
    if color == "gray":
        return ""
    background, foreground = _COLORS[color]
    return f"background-color: {background}; color: {foreground}"


def style_strategy_frame(frame):
    status_columns = [column for column in frame.columns if column in _STATUS_COLUMNS]
    signed_columns = []
    for column in frame.columns:
        label = str(column).split(" · ", 1)[0].casefold()
        if "p/l" in label or label.endswith("net return") or label in {"change", "change (%)", "return", "return (%)"}:
            signed_columns.append(column)
    if frame.empty or not (status_columns or signed_columns) or frame.size > pd.get_option("styler.render.max_elements"):
        return frame
    styled = frame.style
    if status_columns:
        styled.map(lambda value: _cell_style(_status_color(value)), subset=status_columns)
    if signed_columns:
        styled.map(lambda value: _cell_style(_signed_color(value)), subset=signed_columns)
    return styled


def strategy_dataframe(frame, *, default_signal=None, **kwargs):
    if default_signal is not None and "Signal" not in frame.columns:
        frame = frame.assign(Signal=default_signal)
        columns = frame.columns.tolist()
        columns.remove("Signal")
        columns.insert(1, "Signal")
        frame = frame[columns]
    return st.dataframe(style_strategy_frame(frame), **kwargs)


def strategy_badge(status):
    st.badge(status, color=_status_color(status))


def signed_summary(label, value, *, prefix="₹", suffix="", precision=2, help=None):
    st.caption(label, help=help)
    st.badge(f"{prefix}{value:+,.{precision}f}{suffix}", color=_signed_color(value))
