# Investment Committee Agent

A multi-agent investment memo builder for public and private companies. It accepts a company name, optional uploaded documents, public/private company type, online research preference, and produces a structured investment committee memo.

## Streamlit Run

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Local Static Web Run

The original local browser UI is also included:

```bash
python server.py
```

Open `http://127.0.0.1:8000`.

## What It Does

- Accepts any company name.
- Supports public or private company workflows.
- Uploads and extracts text from PDF, DOCX, TXT, Markdown, CSV, and XLSX files.
- Attempts online research using SEC EDGAR for public companies and web search queries for any company.
- Runs six structured agents:
  1. Company extraction
  2. Industry and competitor analysis
  3. Risk identification
  4. Investment thesis creation
  5. Thesis challenge
  6. Final IC memo synthesis
- Produces a committee-ready Markdown memo that can be copied or downloaded.

## Deploy

Use `STREAMLIT_DEPLOYMENT.md` for GitHub and Streamlit Community Cloud instructions. The required deployment files are already included:

- `streamlit_app.py`
- `requirements.txt`
- `.streamlit/config.toml`

## Notes

Online research depends on the machine having internet access. If search or SEC access is unavailable, the app still processes uploaded documents and generates a diligence-ready memo scaffold from the available evidence.

For SEC requests, set a real contact user agent when possible:

```bash
SEC_USER_AGENT="Your Name your.email@example.com" python3 server.py
```
