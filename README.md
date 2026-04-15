# Receipt-to-Excel Backend API

FastAPI backend for:
- uploading receipt images
- structured field extraction with Gemini 1.5 Flash (original color image in, JSON out) using `GOOGLE_API_KEY`
- Myanmar (Burmese): prompt instructs Zawgyi→Unicode normalization, context fixes, and careful handling of subscripts/medials

## Requirements

- **Python 3.10 or newer** (this repo pins **3.12** in `.python-version` when using [uv](https://github.com/astral-sh/uv)). Google’s client stack no longer supports Python 3.9; you will see deprecation noise on 3.9 and should upgrade.
- Google API key for Gemini (Generative Language API enabled for the key’s project)

## Setup

**Recommended:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), then from the project root:

```bash
make setup
```

That installs the `.python-version` interpreter via uv, creates `.venv`, and installs `requirements.txt`. No separate `pip` step is required.

**Without uv:** create a 3.10+ venv yourself (e.g. Homebrew `python@3.12`), then install deps:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On recent macOS, some Homebrew `python@3.13` builds link `pyexpat` against the system `libexpat` and can fail at import time (`_XML_SetAllocTrackerActivationThreshold`). If that happens, either use **uv** as above, or install Homebrew **expat** and run Python with `DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib` (see Homebrew’s expat caveats).

Then, for any venv:

1. Create env file:

```bash
cp .env.example .env.local
```

2. Update `.env.local`:

```env
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-1.5-flash
# Optional stability settings for flaky networks/TLS handshakes:
GEMINI_TIMEOUT_SECONDS=120
GEMINI_CONNECT_TIMEOUT_SECONDS=20
GEMINI_RETRY_ATTEMPTS=3
GEMINI_RETRY_DELAY_SECONDS=1.5
GEMINI_TRUST_ENV=false
PROCESS_ENDPOINT_TIMEOUT_SECONDS=420
```

3. Export env variables into shell:

```bash
set -a
source .env.local
set +a
```

## Run Server

```bash
source .venv/bin/activate
uvicorn main:app --reload
```

Server URL: `http://127.0.0.1:8000`

## Makefile Shortcuts

```bash
make setup
make run
```

Extra helpers:

```bash
make check-health
make upload FILE=/absolute/path/to/receipt.jpg
make process FILE_ID=<uuid> FIELDS='["date","total","items"]'
make test-api
```

## API Endpoints

### 1) Upload receipt image

```bash
curl -X POST \
  -F "file=@/absolute/path/to/receipt.jpg;type=image/jpeg" \
  http://127.0.0.1:8000/upload
```

Example response:

```json
{"file_id":"9fbbf4a4-5d5f-4fa0-9891-347f5b9b4b1f"}
```

### 2) Process receipt with required fields

Replace `FILE_ID_HERE` with the upload response value:

```bash
curl -X POST http://127.0.0.1:8000/process \
  -H "Content-Type: application/json" \
  -d '{
    "file_id":"FILE_ID_HERE",
    "required_fields":["date","total","items"]
  }'
```

Example response:

```json
{
  "date": "2026-04-14",
  "total": "25.60",
  "items": [
    {"name": "Coffee", "price": "3.50"}
  ]
}
```

## Quick Checks

- Health check:

```bash
curl http://127.0.0.1:8000/health
```

- Unknown `file_id` should return `404`.
- Missing/invalid `GOOGLE_API_KEY` or Gemini errors should return `502` from `/process`.

## Notes

- Uploaded files are stored in `uploads/` with UUID filenames.
- Keep secrets in `.env.local` only (do not commit credentials).

## API key and billing project

`GOOGLE_API_KEY` is associated with the Google Cloud project where the key was created (Google AI Studio or APIs & Services). Enable the **Generative Language API** (or use AI Studio) for that project. This app does not use Google Cloud Vision or service account JSON files.

## Troubleshooting

### `ModuleNotFoundError` (e.g. `google.genai`)

Dependencies are not installed in the environment you use to run the app. Install them into your project venv:

```bash
cd /path/to/receipt-holder
make setup
```

Or manually:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Then run the server with that same venv activated (`source .venv/bin/activate` before `uvicorn` or `make run`).

On macOS, if Homebrew Python’s `pip` fails with `pyexpat` / `libexpat` errors, prefer **`make setup` with [uv](https://docs.astral.sh/uv/getting-started/installation/)** (see the Setup section), or install Homebrew **expat** and use the `DYLD_LIBRARY_PATH` workaround described there.

### `/process` never returns or feels “stuck”

The Gemini client uses:
- `GEMINI_TIMEOUT_SECONDS` (default `120`) for request read/write timeout
- `GEMINI_CONNECT_TIMEOUT_SECONDS` (default `20`) for TCP/TLS connect/handshake timeout
- `GEMINI_RETRY_ATTEMPTS` / `GEMINI_RETRY_DELAY_SECONDS` for transient timeout retries
- `GEMINI_TRUST_ENV=false` to ignore proxy/cert environment variables by default

`/process` also has an overall cap via `PROCESS_ENDPOINT_TIMEOUT_SECONDS` (default `180`), so if you increase retries/timeouts, increase this endpoint timeout too (e.g. `420`) so retries can complete.

### `FutureWarning: You are using a non-supported Python version (3.9.x)` (Google)

Your venv was built with **Python 3.9**. Recreate it with **3.10+** (warnings go away and you stay within supported versions for the Gemini client stack):

```bash
cd /Users/aungphyokhine/Documents/Projects/Dev/receipt-holder
rm -rf .venv
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Use whichever `python3.10`–`python3.13` you have (`which python3.12`). Or run `make setup` after installing a newer Python so the Makefile can pick it.
