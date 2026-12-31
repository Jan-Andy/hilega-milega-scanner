"""Detect price patterns on completed Nifty 500 candles."""
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from market_overview import _restore_exchange_bars
from stock_strategy import completed_daily_cutoff, completed_daily_history

DOUBLE_BOTTOM = "Double Bottom"
DOUBLE_TOP = "Double Top"
RANGE_BREAKOUT = "Range Breakout"
RANGE_BREAKDOWN = "Range Breakdown"
ASCENDING_TRIANGLE = "Ascending Triangle"
FAILED_BREAKDOWN = "Failed Breakdown"
DESCENDING_TRIANGLE = "Descending Triangle"
FAILED_BREAKOUT = "Failed Breakout"
BULL_FLAG = "Bull Flag"
BEAR_FLAG = "Bear Flag"
HEAD_AND_SHOULDERS = "Head and Shoulders"
INVERSE_HEAD_AND_SHOULDERS = "Inverse Head and Shoulders"
TRIANGLES = (ASCENDING_TRIANGLE, DESCENDING_TRIANGLE)
FLAGS = (BULL_FLAG, BEAR_FLAG)
SHOULDER_PATTERNS = (HEAD_AND_SHOULDERS, INVERSE_HEAD_AND_SHOULDERS)
PATTERNS = (
    DOUBLE_BOTTOM, DOUBLE_TOP, RANGE_BREAKOUT, RANGE_BREAKDOWN, ASCENDING_TRIANGLE, FAILED_BREAKDOWN,
    DESCENDING_TRIANGLE, FAILED_BREAKOUT, *FLAGS, *SHOULDER_PATTERNS,
)
BULLISH_PATTERNS = (
    DOUBLE_BOTTOM, RANGE_BREAKOUT, ASCENDING_TRIANGLE, FAILED_BREAKDOWN, BULL_FLAG, INVERSE_HEAD_AND_SHOULDERS,
)
CANDLES = ("Open", "High", "Low", "Close", "Volume")
SCANNER_MIN_RELATIVE_VOLUME = 2.0


@dataclass(frozen=True)
class PatternRules:
    pivot_bars: int = 3
    tolerance_pct: float = 3.0
    range_bars: int = 20
    min_volume_ratio: float = 0.0


@dataclass(frozen=True)
class Anchor:
    date: pd.Timestamp
    price: float
    label: str


@dataclass(frozen=True)
class PatternSignal:
    symbol: str
    pattern: str
    side: str
    date: pd.Timestamp
    close: float
    level: float
    volume_ratio: float | None
    anchors: tuple[Anchor, ...]


@dataclass
class PatternScan:
    signals: list[PatternSignal]
    histories: dict[str, pd.DataFrame]
    dates: tuple[pd.Timestamp, ...]
    current: int
    scanned: int
    total: int
    close_sessions: dict[pd.Timestamp, pd.Timestamp] = field(default_factory=dict)


def _daily_bars(history, as_of):
    if not set(CANDLES).issubset(history.columns):
        return pd.DataFrame(columns=list(CANDLES), index=pd.DatetimeIndex([]))
    daily = completed_daily_history(history, as_of, required_columns=CANDLES).loc[:, list(CANDLES)]
    if daily.index.tz is not None:
        daily.index = daily.index.tz_convert("Asia/Kolkata").tz_localize(None)
    daily.index = daily.index.normalize()
    daily = daily.loc[~daily.index.duplicated(keep="last")]
    return daily.loc[daily[list(CANDLES[:4])].gt(0).all(axis=1) & daily["Volume"].ge(0)]


def _weekly_bars(daily, cutoff, expected_counts):
    if daily.empty:
        return daily
    grouped = daily.resample("W-FRI")
    bars = grouped.agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    # An incomplete week could hide a pivot or change its volume.
    counts = grouped.size()
    complete = counts.eq(expected_counts.reindex(counts.index))
    return bars.loc[complete & (bars.index < cutoff)]


def _confirmed_pivots(values, width, *, low):
    compare = pd.Series.lt if low else pd.Series.gt
    pivots = pd.Series(True, index=values.index)
    for offset in range(1, width + 1):
        pivots &= compare(values, values.shift(offset)) & compare(values, values.shift(-offset))
    return pivots


def _double_pattern(bars, pos, pivots, rules, *, bottom):
    candidates = pivots[pivots <= pos - rules.pivot_bars]
    if len(candidates) < 2:
        return None
    first, second = candidates[-2:]
    if pos - first > 60 or second - first <= rules.pivot_bars:
        return None

    extremes = bars["Low"] if bottom else bars["High"]
    swings = bars["High"] if bottom else bars["Low"]
    a, b = extremes.iat[first], extremes.iat[second]
    if abs(a - b) / ((a + b) / 2) > rules.tolerance_pct / 100:
        return None

    between = swings.iloc[first + 1:second]
    level_date = between.idxmax() if bottom else between.idxmin()
    level = swings.at[level_date]
    margin = level - max(a, b) if bottom else min(a, b) - level
    if margin < 0.02 * ((a + b) / 2):
        return None

    closes = bars["Close"].iloc[second:pos]
    if bottom:
        invalid = extremes.iloc[second + 1:pos + 1].lt(min(a, b)).any()
        confirmed = bars["Close"].iat[pos] > level and closes.le(level).all()
    else:
        invalid = extremes.iloc[second + 1:pos + 1].gt(max(a, b)).any()
        confirmed = bars["Close"].iat[pos] < level and closes.ge(level).all()
    if invalid or not confirmed:
        return None

    name = "Low" if bottom else "High"
    return level, (
        Anchor(bars.index[first], a, f"{name} 1"),
        Anchor(level_date, level, "Neckline pivot"),
        Anchor(bars.index[second], b, f"{name} 2"),
    )


def _recent_pivots(pivots, pos, rules, touches):
    start = max(0, pos - rules.range_bars)
    confirmed = pos - rules.pivot_bars
    return pivots[(pivots >= start) & (pivots <= confirmed)][-touches:]


def _triangle_pattern(bars, pos, high_pivots, low_pivots, rules, *, ascending):
    # Require two alternating touches on each side, all confirmed by this close.
    highs = _recent_pivots(high_pivots, pos, rules, 2)
    lows = _recent_pivots(low_pivots, pos, rules, 2)
    if len(highs) != 2 or len(lows) != 2:
        return None
    first_high, last_high = highs
    first_low, last_low = lows
    if not (first_high < first_low < last_high < last_low or first_low < first_high < last_low < last_high):
        return None

    flat, moving = (highs, lows) if ascending else (lows, highs)
    flat_values, moving_values = (bars["High"], bars["Low"]) if ascending else (bars["Low"], bars["High"])
    direction = 1 if ascending else -1
    flat_a, flat_b = flat_values.iloc[flat]
    move_a, move_b = moving_values.iloc[moving]
    if abs(flat_a - flat_b) > (rules.tolerance_pct / 100) * ((flat_a + flat_b) / 2):
        return None
    level = max(flat_a, flat_b) if ascending else min(flat_a, flat_b)
    inner = min(flat_a, flat_b) if ascending else max(flat_a, flat_b)
    if not direction * move_a < direction * move_b < direction * inner:
        return None
    if (direction * moving_values.iloc[moving[-1] + 1:pos + 1]).lt(direction * move_b).any():
        return None
    closes = bars["Close"]
    if direction * (closes.iat[pos] - level) <= 0:
        return None
    if (direction * closes.iloc[flat[0]:pos]).gt(direction * level).any():
        return None

    flat_label = "Resistance" if ascending else "Support"
    first_label, last_label = ("Swing low 1", "Higher swing low") if ascending else ("Swing high 1", "Lower swing high")
    anchors = (
        Anchor(bars.index[flat[0]], flat_a, f"{flat_label} touch 1"),
        Anchor(bars.index[flat[1]], flat_b, f"{flat_label} touch 2"),
        Anchor(bars.index[moving[0]], move_a, first_label),
        Anchor(bars.index[moving[1]], move_b, last_label),
    )
    return level, tuple(sorted(anchors, key=lambda anchor: anchor.date))


def _flag_pattern(bars, pos, *, bullish):
    direction = 1 if bullish else -1
    closes = bars["Close"]
    highs, lows = bars["High"], bars["Low"]
    # Try the shortest valid 3–8 bar pullback after a three-bar pole.
    for pause in range(3, 9):
        pole_end = pos - pause - 1
        pole_start = pole_end - 3
        if pole_start < 0:
            break
        base, peak = closes.iat[pole_start], closes.iat[pole_end]
        pole = direction * (peak - base)
        if pole < 0.08 * base:
            continue

        pullback = bars.iloc[pole_end + 1:pos]
        high, low = pullback["High"].max(), pullback["Low"].min()
        level = high if bullish else low
        retracement = peak - low if bullish else high - peak
        if not 0 < retracement <= 0.50 * pole or direction * (closes.iat[pos - 1] - peak) >= 0:
            continue
        # The high and low of the pullback end flat or counter to the pole.
        if any(direction * (prices.iat[pos - 1] - prices.iat[pole_end + 1]) > 0 for prices in (highs, lows)):
            continue
        if direction * (closes.iat[pos] - level) <= 0:
            continue

        anchors = (
            Anchor(bars.index[pole_start], base, "Pole start"),
            Anchor(bars.index[pole_end], peak, "Pole end"),
            Anchor(pullback["High"].idxmax(), high, "Flag high"),
            Anchor(pullback["Low"].idxmin(), low, "Flag low"),
        )
        return level, tuple(sorted(anchors, key=lambda anchor: anchor.date))
    return None


def _shoulder_pattern(bars, pos, high_pivots, low_pivots, rules, *, inverse):
    extreme_pivots, neck_pivots = (low_pivots, high_pivots) if inverse else (high_pivots, low_pivots)
    extremes, neck = (bars["Low"], bars["High"]) if inverse else (bars["High"], bars["Low"])
    pivots = _recent_pivots(extreme_pivots, pos, rules, 3)
    if len(pivots) != 3:
        return None
    left, head, right = pivots
    left_neck = neck_pivots[(neck_pivots > left) & (neck_pivots < head)]
    right_neck = neck_pivots[(neck_pivots > head) & (neck_pivots < right)]
    if not len(left_neck) or not len(right_neck):
        return None

    direction = 1 if inverse else -1
    left_price, head_price, right_price = extremes.iloc[pivots]
    shoulder_average = (left_price + right_price) / 2
    if abs(left_price - right_price) > shoulder_average * rules.tolerance_pct / 100:
        return None
    head_height = min(direction * left_price, direction * right_price) - direction * head_price
    if head_height < 0.02 * shoulder_average:
        return None

    neck_a = left_neck[(direction * neck.iloc[left_neck]).argmax()]
    neck_b = right_neck[(direction * neck.iloc[right_neck]).argmax()]
    first_price, last_price = neck.iloc[[neck_a, neck_b]]
    if min(direction * first_price, direction * last_price) <= max(direction * left_price, direction * right_price):
        return None
    slope = (last_price - first_price) / (neck_b - neck_a)
    level = last_price + slope * (pos - neck_b)
    if level <= 0 or _crossed_neckline_earlier(bars["Close"], pos, right, neck_b, last_price, slope, direction):
        return None
    if direction * (bars["Close"].iat[pos] - level) <= 0:
        return None
    if (direction * extremes.iloc[right + 1:pos + 1]).lt(direction * head_price).any():
        return None

    return level, (
        Anchor(bars.index[left], left_price, "Left shoulder"),
        Anchor(bars.index[neck_a], first_price, "Neckline 1"),
        Anchor(bars.index[head], head_price, "Head"),
        Anchor(bars.index[neck_b], last_price, "Neckline 2"),
        Anchor(bars.index[right], right_price, "Right shoulder"),
    )


def _crossed_neckline_earlier(closes, pos, right_shoulder, neck_index, neck_price, slope, direction):
    # The neckline slopes in bar space, independent of calendar gaps.
    return any(
        direction * (closes.iat[bar] - (neck_price + slope * (bar - neck_index))) > 0
        for bar in range(right_shoulder, pos)
    )


def _range_pattern(bars, pos, lookback, pattern):
    if pos < lookback:
        return None
    ceiling = pattern in (RANGE_BREAKOUT, FAILED_BREAKOUT)
    reference = bars["High" if ceiling else "Low"].iloc[pos - lookback:pos]
    pivot_date = reference.idxmax() if ceiling else reference.idxmin()
    level = reference.at[pivot_date]
    close = bars["Close"].iat[pos]
    if pattern in (FAILED_BREAKDOWN, FAILED_BREAKOUT):
        wick = bars["High" if ceiling else "Low"].iat[pos]
        if not (close < level < wick if ceiling else wick < level < close):
            return None
        return level, (
            Anchor(reference.index[0], level, "Range start"),
            Anchor(pivot_date, level, "Prior resistance" if ceiling else "Prior support"),
            Anchor(bars.index[pos], wick, "Breakout wick" if ceiling else "Breakdown wick"),
        )
    if (ceiling and close <= level) or (not ceiling and close >= level):
        return None
    return level, (Anchor(reference.index[0], level, "Range start"),
                   Anchor(pivot_date, level, "Range high" if ceiling else "Range low"))


def detect_patterns(symbol, bars, dates, rules, patterns=PATTERNS):
    if bars.empty:
        return []
    closes = bars["Close"]
    volume = bars["Volume"]
    prior_avg = volume.shift().rolling(rules.range_bars).mean()
    pivots = {
        pattern: _confirmed_pivots(bars[column], rules.pivot_bars, low=bottom).to_numpy().nonzero()[0]
        for pattern, column, bottom in ((DOUBLE_BOTTOM, "Low", True), (DOUBLE_TOP, "High", False))
        if pattern in patterns or any(name in patterns for name in (*TRIANGLES, *SHOULDER_PATTERNS))
    }
    signals = []
    for pos in bars.index.get_indexer(dates):
        if pos < 1:
            continue
        date = bars.index[pos]
        close = closes.iat[pos]
        average = prior_avg.iat[pos]
        ratio = float(volume.iat[pos] / average) if average > 0 else None
        if rules.min_volume_ratio and (ratio is None or ratio < rules.min_volume_ratio):
            continue
        for pattern in patterns:
            side = "Buy" if pattern in BULLISH_PATTERNS else "Sell"
            if pattern in TRIANGLES:
                setup = _triangle_pattern(
                    bars, pos, pivots[DOUBLE_TOP], pivots[DOUBLE_BOTTOM], rules, ascending=pattern == ASCENDING_TRIANGLE,
                )
            elif pattern in FLAGS:
                setup = _flag_pattern(bars, pos, bullish=pattern == BULL_FLAG)
            elif pattern in SHOULDER_PATTERNS:
                setup = _shoulder_pattern(
                    bars, pos, pivots[DOUBLE_TOP], pivots[DOUBLE_BOTTOM], rules, inverse=pattern == INVERSE_HEAD_AND_SHOULDERS,
                )
            elif pattern in (DOUBLE_BOTTOM, DOUBLE_TOP):
                setup = _double_pattern(bars, pos, pivots[pattern], rules, bottom=side == "Buy")
            else:
                setup = _range_pattern(bars, pos, rules.range_bars, pattern)
            if setup is None:
                continue
            level, anchors = setup
            signals.append(PatternSignal(symbol, pattern, side, date, close, level, ratio, anchors))
    return signals


def _completed_pattern_daily(market, as_of):
    return {symbol: bars for symbol, history in market.prices.items()
            if not (bars := _daily_bars(history, as_of)).empty}


def _market_calendar(daily):
    # Ignore dates too sparsely reported to build comparable market candles.
    counts = Counter(date for bars in daily.values() for date in bars.index)
    minimum_coverage = (len(daily) + 1) // 2
    return pd.DatetimeIndex(sorted(date for date, count in counts.items() if count >= minimum_coverage))


def scan_chart_patterns(market, as_of, interval, rules, patterns, recent_bars, *, exchange_fallback):
    daily = _completed_pattern_daily(market, as_of)
    total = len(market.prices.keys() | market.missing.keys())
    calendar = _market_calendar(daily)
    if calendar.empty:
        return PatternScan([], {}, (), 0, 0, total)
    daily = {symbol: bars.loc[bars.index.isin(calendar)] for symbol, bars in daily.items()}
    if exchange_fallback:
        nonempty = {symbol: bars for symbol, bars in daily.items() if not bars.empty}
        _restore_exchange_bars(nonempty, calendar[-1])
        daily.update({symbol: bars.loc[bars.index.isin(calendar)] for symbol, bars in nonempty.items()})
    return _scan_pattern_histories(daily, calendar, total, as_of, interval, rules, patterns, recent_bars)


def _scan_pattern_histories(daily, calendar, total, as_of, interval, rules, patterns, recent_bars):
    if interval == "Weekly":
        cutoff = completed_daily_cutoff(as_of)
        expected_counts = calendar.to_series().resample("W-FRI").size()
        reference_index = expected_counts.loc[expected_counts.gt(0)].index
        dates = tuple(reference_index[reference_index < cutoff][-recent_bars:])
        histories = {symbol: _weekly_bars(bars, cutoff, expected_counts) for symbol, bars in daily.items()}
    else:
        reference_index = calendar
        dates = tuple(calendar[-recent_bars:])
        histories = daily

    if not dates:
        return PatternScan([], {}, (), 0, 0, total)
    signals, matched_histories = [], {}
    current = scanned = 0
    pivot = rules.pivot_bars
    minimums = {
        DOUBLE_BOTTOM: 3 * pivot + 2, DOUBLE_TOP: 3 * pivot + 2,
        ASCENDING_TRIANGLE: 3 * pivot + 3, DESCENDING_TRIANGLE: 3 * pivot + 3,
        BULL_FLAG: 7, BEAR_FLAG: 7, HEAD_AND_SHOULDERS: 4 * pivot + 3, INVERSE_HEAD_AND_SHOULDERS: 4 * pivot + 3,
    }
    minimum = min(minimums.get(pattern, rules.range_bars + 1) for pattern in patterns)
    if rules.min_volume_ratio:
        minimum = max(minimum, rules.range_bars + 1)
    for symbol, bars in histories.items():
        if bars.empty:
            continue
        # Keep the continuous suffix of the market calendar before each signal.
        # An absent candle can hide a pivot or a range extreme.
        positions = reference_index.get_indexer(bars.index)
        gaps = pd.Series(positions, index=bars.index).diff().ne(1)
        segments = bars.groupby(gaps.cumsum(), sort=False)
        symbol_signals = []
        symbol_scanned = symbol_current = False
        for _, segment in segments:
            eligible = segment.index[minimum - 1:].intersection(dates)
            if eligible.empty:
                continue
            symbol_scanned = True
            symbol_current |= dates[-1] in eligible
            symbol_signals.extend(detect_patterns(symbol, segment, eligible, rules, patterns))
        current += symbol_current
        scanned += symbol_scanned
        if symbol_signals:
            signals.extend(symbol_signals)
            matched_histories[symbol] = bars

    signals.sort(key=lambda signal: (-signal.date.value, signal.symbol, signal.pattern))
    close_sessions = {}
    if interval == "Weekly":
        week_ends = calendar.to_series().resample("W-FRI").last()
        close_sessions = week_ends.loc[list(dates)].to_dict()
    return PatternScan(signals, matched_histories, dates, current, scanned, total, close_sessions)
