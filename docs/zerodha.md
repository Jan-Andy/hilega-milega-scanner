# Zerodha holdings

[Market Desk quick start](../README.md#start-the-dashboard)

Use **Kite Connect Personal (Free)** for this integration. Market Desk imports demat holdings and saves the last successful snapshot locally. The optional AI Stock Brief has its own credentials. [Zerodha plan details](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/what-are-the-charges-for-kite-apis)

1. Sign in to the [Kite Connect developer portal](https://developers.kite.trade/) and open **My Apps**. Create or open a Personal app for your Zerodha Client ID. Set the redirect URL to `http://127.0.0.1:8501/` and leave the optional postback URL blank. [Zerodha setup guide](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/how-do-i-sign-up-for-kite-connect)
2. Create the [private settings file](ai.md#private-settings-file). Add the app's API key and secret along with your brokerage Client ID.

   ```toml
   [zerodha]
   api_key = "your-kite-app-key"
   api_secret = "your-kite-app-secret"
   client_id = "your-zerodha-client-id"
   ```

3. Open **Portfolio → Zerodha Holdings → Sign in to Zerodha Kite**. Enter your brokerage login details on Kite and continue in the tab it returns to Market Desk.
4. Click **Import holdings** to save quantities, shares awaiting settlement (T1), and average buy prices. Reimport after your holdings change.

You can also supply the broker credentials via `ZERODHA_API_KEY`, `ZERODHA_API_SECRET`, and `ZERODHA_CLIENT_ID`. Environment variables override the corresponding file values.

Paid Kite Connect market data is optional for this workflow. To check Developer Credits, open **Available credits** on the [Kite developer Billing page](https://developers.kite.trade/billing).

## Valuation and price refresh

Estimated total value and P/L use Market Desk prices and include T1 quantities. **Zerodha Holdings** checks prices every 30 minutes while the tab is open. **Refresh prices now** checks immediately. The price sources are NSE quotes, Yahoo Finance intraday bars, and NSE session closes for NSE holdings without an intraday quote.

| Price status | What the estimate uses |
| --- | --- |
| **Current** | A price within Market Desk's 45-minute freshness window during normal weekday sessions. The table shows its source and timestamp. |
| **Stale** | A price older than that window. The estimate includes it and flags the row. |
| **Missing** | No usable price. The estimate omits that holding and shows how many holdings it covers. |

Estimated P/L also excludes holdings with no positive average buy price. Expand **Kite figures at import** to see the original broker prices and P/L.

## Holding charts and AI reviews

Click a holding in the valuation table to open its exchange-specific price, volume, and RSI chart. Its **AI Stock Brief** uses public price history, including the 20-session return and 200-day moving average when enough history is available.

For an analysis of your saved portfolio, expand **AI Portfolio Review** and choose **Share holdings and generate review**. This sends the displayed symbols, exchanges, quantities, average buy prices, market prices, and estimated value and P/L to OpenAI. The review summarizes concentration, unrealized P/L, and data gaps. Account identifiers, credentials, and tokens stay out of the request. Refreshing prices or opening a chart never shares your positions. Both AI features use the [OpenAI setup guide](ai.md#add-the-openai-section).

## Saved snapshots and reconnecting

The snapshot stays in `~/.market-desk/portfolio.sqlite3` under your configured Client ID. It remains available when you disconnect or the Kite session expires. **Disconnect** clears the Kite token for that dashboard session. Sign in again to import a new snapshot. Market Desk uses Kite for authentication and holdings retrieval.
