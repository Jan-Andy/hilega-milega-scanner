import pandas as pd
import requests

from hm_scanner import NSE_EQUITY_CSV, USER_AGENT, read_listings_csv

NSE_SECURITIES_PAGE = "https://www.nseindia.in/static/market-data/securities-available-for-trading"
NSE_IPO_PAGE = "https://www.nseindia.in/market-data/all-upcoming-issues-ipo"
NSE_SME_CSV = "https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"
NSE_IPO_ROOT = "https://www.nseindia.in/api/"
IPO_FEEDS = {
    "Upcoming issue": "all-upcoming-issues?category=ipo",
    "Issue open": "ipo-current-issue",
    "Issue closed": "public-past-issues",
}
EQUITY_COLUMNS = ["Symbol", "Company", "Segment", "Listed on"]
UPCOMING_COLUMNS = ["Symbol", "Company", "Segment", "Listing date", "Issue closes", "Status"]


def load_listed_equities():
    frames = []
    unavailable = []
    for segment, url, company, date, date_format in (
        ("Mainboard", NSE_EQUITY_CSV, "NAME OF COMPANY", "DATE OF LISTING", "%d-%b-%Y"),
        ("SME", NSE_SME_CSV, "NAME_OF_COMPANY", "DATE_OF_LISTING", "%d-%b-%y"),
    ):
        try:
            data = read_listings_csv(url)[["SYMBOL", company, date]].rename(
                columns={"SYMBOL": "Symbol", company: "Company", date: "Listed on"},
            )
        except (requests.RequestException, ValueError, KeyError):
            unavailable.append(segment)
            continue

        data["Symbol"] = data["Symbol"].str.strip().str.upper()
        data["Company"] = data["Company"].str.strip()
        data["Listed on"] = pd.to_datetime(data["Listed on"], format=date_format, errors="coerce")
        data["Segment"] = segment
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
