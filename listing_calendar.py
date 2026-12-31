from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from hm_scanner import NSE_EQUITY_CSV, USER_AGENT, nse_cash_session, read_listings_csv

NSE_SECURITIES_PAGE = "https://www.nseindia.in/static/market-data/securities-available-for-trading"
NSE_IPO_PAGE = "https://www.nseindia.in/market-data/all-upcoming-issues-ipo"
NSE_SME_CSV = "https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"
NSE_IPO_ROOT = "https://www.nseindia.in/api/"
IPO_FEEDS = {
    "Upcoming issue": "all-upcoming-issues?category=ipo",
    "Issue open": "ipo-current-issue",
    "Issue closed": "public-past-issues",
}
EQUITY_COLUMNS = ["Symbol", "Company", "Segment", "Listed on", "Series", "ISIN"]
IPO_PRICE = "IPO price (₹)"
CURRENT_PRICE = "Current price (₹)"
IPO_GAIN = "Gain (%)"
PRICE_AS_OF = "Price as of"
SERIES_FAMILY = {"BE": "EQ", "BZ": "EQ", "ST": "SM"}
UPCOMING_COLUMNS = ["Symbol", "Company", "Segment", "Listing date", "Issue closes", "Status"]


def load_listed_equities():
    frames = []
    unavailable = []
    for segment, url, company, date, isin, date_format in (
        ("Mainboard", NSE_EQUITY_CSV, "NAME OF COMPANY", "DATE OF LISTING", "ISIN NUMBER", "%d-%b-%Y"),
        ("SME", NSE_SME_CSV, "NAME_OF_COMPANY", "DATE_OF_LISTING", "ISIN_NUMBER", "%d-%b-%y"),
    ):
        try:
            data = read_listings_csv(url)[["SYMBOL", company, date, "SERIES", isin]].rename(
                columns={
                    "SYMBOL": "Symbol", company: "Company", date: "Listed on",
                    "SERIES": "Series", isin: "ISIN",
                },
            )
        except (requests.RequestException, ValueError, KeyError):
            unavailable.append(segment)
            continue

        data["Symbol"] = data["Symbol"].str.strip().str.upper()
        data["Company"] = data["Company"].str.strip()
        data["Listed on"] = pd.to_datetime(data["Listed on"], format=date_format, errors="coerce")
        data["Segment"] = segment
        for column in ("Series", "ISIN"):
            data[column] = data[column].str.strip().str.upper()
        data = data.dropna(subset=["Symbol", "Company", "Listed on"])
        frames.append(data.loc[data["Symbol"].ne("") & data["Company"].ne(""), EQUITY_COLUMNS])
    equities = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=EQUITY_COLUMNS)
    return equities.drop_duplicates("Symbol"), unavailable


def recent_listings(equities, today):
    start = today - pd.DateOffset(years=2)
    recent = equities.loc[equities["Listed on"].between(start, today)]
    return recent.sort_values(["Listed on", "Symbol"], ascending=[False, True])


def load_ipo_issues():
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", "Referer": NSE_IPO_PAGE}
    feeds, unavailable = {}, []
    for status, endpoint in IPO_FEEDS.items():
        try:
            response = requests.get(NSE_IPO_ROOT + endpoint, headers=headers, timeout=12)
            response.raise_for_status()
            issues = response.json()
            if not isinstance(issues, list):
                raise ValueError("Unexpected IPO feed format.")
            feeds[status] = issues
        except (requests.RequestException, ValueError):
            unavailable.append(status)
    return feeds, unavailable


def load_listing_closes(cutoff):
    def load(date):
        try:
            return nse_cash_session(date)
        except (requests.RequestException, ValueError, KeyError):
            return None

    dates = pd.date_range(end=cutoff - pd.Timedelta(days=1), periods=7)
    with ThreadPoolExecutor(max_workers=5) as pool:
        sessions = [session for session in pool.map(load, dates) if session is not None]
    if not sessions:
        return pd.DataFrame(columns=["Symbol", "Series", "ISIN", "Close", "Date"])
    return pd.concat(sessions, ignore_index=True).rename(columns={"TckrSymb": "Symbol", "SctySrs": "Series"})


def listing_performance(recent, issues, closes, quote_prices, quote_times):
    issue_columns = ["symbol", "securityType", "listingDate", "issuePrice"]
    offers = pd.DataFrame(issues, columns=issue_columns)
    offers = offers.loc[offers["securityType"].isin(["Equity", "SME"])].copy()
    offers["Symbol"] = offers["symbol"].str.strip().str.upper().astype("string")
    offers["Listed on"] = pd.to_datetime(offers["listingDate"], format="%d-%b-%Y", errors="coerce")
    offers[IPO_PRICE] = pd.to_numeric(
        offers["issuePrice"].astype("string").str.strip().str.replace(",", "", regex=False), errors="coerce",
    )
    # Avoid choosing a price if NSE returns conflicting records for one listing.
    offers = offers.loc[offers[IPO_PRICE].gt(0) & offers[IPO_PRICE].lt(float("inf"))]
    offers = offers.dropna(subset=["Symbol", "Listed on"]).drop_duplicates(["Symbol", "Listed on", IPO_PRICE])
    offers = offers.drop_duplicates(["Symbol", "Listed on"], keep=False)
    rows = recent.merge(offers[["Symbol", "Listed on", IPO_PRICE]], on=["Symbol", "Listed on"], how="left")

    # A security can switch between EQ and BE/BZ or between SM and ST. Match its ISIN
    # and use the most recent priced session, preferring its current series on ties.
    keys = ["Symbol", "ISIN", "Series family"]
    listings = rows.assign(**{"Series family": rows["Series"].replace(SERIES_FAMILY)})
    cash = closes.assign(**{
        "Series family": closes["Series"].replace(SERIES_FAMILY),
        "Close": pd.to_numeric(closes["Close"], errors="coerce"),
    }).dropna(subset=keys)
    cash = cash.loc[cash["Close"].gt(0) & cash["Close"].lt(float("inf"))]
    matched = listings.reset_index().merge(cash, on=keys, how="inner", suffixes=("", " traded"))
    matched = matched.loc[matched["Date"].ge(matched["Listed on"])]
    matched = matched.assign(current_series=matched["Series"].eq(matched["Series traded"]))
    matched = matched.sort_values(["Date", "current_series"]).drop_duplicates("index", keep="last")
    matched = matched.set_index("index").reindex(rows.index)
    close = matched["Close"]
    rows[CURRENT_PRICE] = quote_prices.reset_index(drop=True).combine_first(close)
    close_dates = pd.to_datetime(matched["Date"]).dt.strftime("%d %b %Y close").where(close.notna())
    rows[PRICE_AS_OF] = quote_times.reset_index(drop=True).combine_first(close_dates)
    rows[IPO_GAIN] = ((rows[CURRENT_PRICE] / rows[IPO_PRICE] - 1) * 100).round(2)
    return rows[["Symbol", IPO_PRICE, CURRENT_PRICE, IPO_GAIN, "Listed on", PRICE_AS_OF, "Segment", "Company"]]


def upcoming_listings(feeds, listed_symbols, today):
    rows = []
    recent_close = today - pd.Timedelta(days=14)
    for status, issues in feeds.items():
        for issue in issues:
            board = str(issue.get("securityType") or issue.get("segment") or issue.get("series") or "").strip().upper()
            segment = {"EQUITY": "Mainboard", "EQ": "Mainboard", "SME": "SME", "SM": "SME", "ST": "SME"}.get(board)
            if segment is None:
                continue
            symbol = str(issue.get("symbol") or "").strip().upper()
            company = str(issue.get("companyName") or issue.get("company") or "").strip()
            if not company or symbol in listed_symbols:
                continue
            listing = pd.to_datetime(issue.get("listingDate"), errors="coerce")
            closing = pd.to_datetime(
                issue.get("issueEndDate") or issue.get("ipoEndDate") or issue.get("orderEndDate"), errors="coerce",
            )
            if pd.notna(listing):
                if listing < today:
                    continue
            elif status == "Issue closed":
                if pd.isna(closing) or not recent_close <= closing <= today:
                    continue
            elif pd.notna(closing) and closing < today:
                continue

            rows.append({
                "Symbol": symbol or "—",
                "Company": company,
                "Segment": segment,
                "Listing date": listing if pd.notna(listing) else pd.NaT,
                "Issue closes": closing if pd.notna(closing) else pd.NaT,
                "Status": "Listing scheduled" if pd.notna(listing) else status,
                "Issue key": symbol or company.casefold(),
            })
    if not rows:
        return pd.DataFrame(columns=UPCOMING_COLUMNS)

    calendar = pd.DataFrame(rows).sort_values(["Listing date", "Issue closes", "Company"], na_position="last")
    return calendar.drop_duplicates("Issue key")[UPCOMING_COLUMNS]
