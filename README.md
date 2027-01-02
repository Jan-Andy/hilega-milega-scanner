# Market Desk

*NSE watchlists, charts, and backtests*

Market Desk is a local dashboard and command-line tool for screening NSE stocks. It brings strategy matches, interactive charts, and historical backtests together so you can inspect and compare trading rules across individual stocks or the Nifty 500.

<a name="installation-and-setup"></a>

## Start the dashboard

You’ll need **Python 3.11 or later**, **Git**, a browser, and an internet connection for market data. If you already have the repository, open its folder and start at the virtual environment command.

### macOS Terminal

Check your Python version with `python3 --version`.

```sh
git clone https://github.com/Jan-Andy/hilega-milega-scanner.git
cd hilega-milega-scanner
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run dashboard.py --server.address 127.0.0.1
```

### Windows PowerShell

Check your Python version with `py --version`. If your installation uses `python`, use it for the version check and the virtual environment command.

```powershell
git clone https://github.com/Jan-Andy/hilega-milega-scanner.git
Set-Location hilega-milega-scanner
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open [Market Desk](http://127.0.0.1:8501) on the machine running the app. Press **Ctrl+C** in the terminal to stop it. Scans, charts, backtests, manual holdings, and paper trades run without API keys.

## Guides

- [Zerodha holdings](docs/zerodha.md) covers Kite setup, holdings import, prices, and saved snapshots.
- [AI setup and reviews](docs/ai.md) covers OpenAI key setup on macOS and Windows, Stock Briefs, and Portfolio Review.
- [Strategies and paper trading](docs/strategies.md) covers scanner rules, what to use when, backtest assumptions, and worked examples.
- [15-minute swing alerts and Telegram](docs/swing-alerts.md) covers the watchlist, validation and remote runner.
- [Dashboard UI guide](docs/ui.md) covers navigation, Home panels, charts, screenshots, and the project structure.

## Disclaimer

For research and educational use. Signals and backtests use historical market data and simulated execution assumptions. Results are sensitive to data coverage, costs, and the rules chosen for the simulation.

## License

License terms are unspecified in this checkout.
