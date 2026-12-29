# AI setup and reviews

[Market Desk quick start](../README.md#start-the-dashboard)

## Get an OpenAI API key

The same OpenAI API key enables **AI Stock Brief** and **AI Portfolio Review**. Create a key for your project on the [OpenAI Platform API Keys page](https://platform.openai.com/api-keys). Check that the organization the project belongs to has API credits or billing configured. OpenAI API usage is billed separately from ChatGPT. [OpenAI API setup guide](https://developers.openai.com/api/docs/quickstart)

## Private settings file

Create `~/.market-desk/integrations.toml` on macOS or `$HOME\.market-desk\integrations.toml` in Windows PowerShell. Create the `.market-desk` folder first if needed. Keep this file outside the repository and accessible only to your user account. On macOS, run `chmod 600 ~/.market-desk/integrations.toml`. The OpenAI and Zerodha integrations use this same file. Add the sections for the features you use.

### macOS Terminal

Open or create the private settings file in your Mac home folder. These commands preserve your existing file and any saved Zerodha settings.

```sh
mkdir -p -m 700 "$HOME/.market-desk"
(umask 077; touch "$HOME/.market-desk/integrations.toml")
chmod 600 "$HOME/.market-desk/integrations.toml"
open -e "$HOME/.market-desk/integrations.toml"
```

### Windows PowerShell

Open or create the file at `%USERPROFILE%\.market-desk\integrations.toml`. These commands open the existing file if you already use Zerodha.

```powershell
$marketDeskDir = Join-Path $env:USERPROFILE '.market-desk'
$marketDeskSettings = Join-Path $marketDeskDir 'integrations.toml'
New-Item -ItemType Directory -Path $marketDeskDir -Force | Out-Null
if (-not (Test-Path -LiteralPath $marketDeskSettings)) {
    New-Item -ItemType File -Path $marketDeskSettings | Out-Null
}
notepad.exe $marketDeskSettings
```

## Add the OpenAI section

Append this block below any existing `[zerodha]` section, or update the existing `[openai]` section if you already have one. Replace the placeholder inside the quotes and save the file. Use UTF-8 without a byte order mark if your editor offers an encoding choice.

```toml
[openai]
api_key = "your-openai-api-key"
# model = "gpt-5.4-mini"
```

The model line is optional. Market Desk uses `gpt-5.4-mini` by default. The `OPENAI_API_KEY` and `OPENAI_MODEL` process environment variables override the corresponding file values if set. Keep the key in your private settings file, outside Git.

## AI Stock Brief

First, [add your OpenAI key](#add-the-openai-section). Open **Long-Term Holdings → Long-Term Buy Research** and click a stock. **AI Stock Brief** summarizes the 200-day trend, latest reported quarter, valuation against sector peers, and gaps to investigate. The existing Buy / Wait / Avoid status comes from the rule-based screen. The AI receives only the selected stock's public research figures and screen checks. Requests use your OpenAI API account and may incur usage charges. See [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

## Test the AI features

1. Reload [Market Desk](http://127.0.0.1:8501/). If you need to start it, use the [dashboard launch commands](../README.md#start-the-dashboard) for your operating system.
2. To test the key with public data, click a stock in **Long-Term Holdings → Long-Term Buy Research** or select a holding in **Portfolio → Zerodha Holdings**. Look for the **AI Stock Brief**.
3. To test the review with your own holdings, open **Portfolio → Zerodha Holdings**. If you have no saved holdings snapshot, follow the [Zerodha holdings guide](zerodha.md) to sign in to Kite and click **Import holdings**. A saved snapshot also works.
4. Expand **AI Portfolio Review** and click **Share holdings and generate review**. This sends the displayed holding symbols, quantities, average buy prices, market prices, and estimated value and P/L to OpenAI. A successful review shows concentration, estimated P/L, and price coverage or data gaps.

If Market Desk still asks for a key, check the filename, section name, and quotes around the key. If the review is unavailable after the key is detected, check [OpenAI API billing](https://platform.openai.com/settings/organization/billing/overview) and confirm the configured model is available to your project.
