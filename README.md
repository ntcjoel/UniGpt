# UniGpt

Minimal DeepSeek API proxy with access logging and a web dashboard.

## Prerequisites

- Docker (with Compose plugin)
- DeepSeek API key ([platform.deepseek.com](https://platform.deepseek.com/api_keys))

## Deploy

```bash
git clone git@github.com:ntcjoel/UniGpt.git
cd UniGpt

# Create .env with your API key (never commit this file)
echo "DS_KEY=sk-your-key-here" > .env

# Start
mkdir -p data
docker compose up -d --build
```

Service listens on port **1928**.

## Usage

### Ask a question

```bash
curl -X POST -d "your question" http://<host>:1928/ask
```

Response is plain text — just the answer, no JSON.

### iOS Shortcuts

1. Add **Dictate Text** (language: your language)
2. Add **Get Contents of URL**
   - URL: `http://<host>:1928/ask`
   - Method: `POST`
   - Request Body: **Text** → select *Dictated Text* variable
3. Add **Show Result** → *Contents of URL*

Trigger via Siri ("Hey Siri, Ask") or add to Home Screen.

### View logs

Open `http://<host>:1928/asklog` in a browser.

- Summary cards: total requests, total/prompt/completion tokens
- Paginated table: 20 rows per page
- Columns: time, device, IP, question, answer, token breakdown
- Auto-caps at **10,000** rows (oldest deleted first)

## Data

All logs stored in `./data/logs.db` (SQLite). Persisted outside the container — rebuilds won't lose data. To wipe logs: delete `./data/logs.db` and restart.

## Privacy

- `.env` contains your API key — **never commit it**. It is in `.gitignore`.
- All data stays on your server. Nothing is sent anywhere except to DeepSeek API.
- Logs include IP and User-Agent. If this is exposed to others, consider placing the service behind auth or a firewall.
