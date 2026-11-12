# Job Application CV Automator

CLI tool that automates tailoring a CV for each job application. Give it a job posting (as a URL or as pasted text) and it uses Claude AI to customize your CV to match the role, generating a ready-to-send PDF.

It **does not** submit or send the CV anywhere — it produces a PDF in `output/` that you upload manually.

## How it works

```
Job posting (URL or text)  →  AI customization  →  PDF out
```

1. **Input** — two modes:
   - `main.py`: paste a URL, Playwright scrapes title, company, and description (LinkedIn or generic career pages)
   - `main_texto.py`: paste the full text of the offer directly (useful for WhatsApp/email offers or sites that block scraping); Claude extracts title and company from the text
2. **Customize** — Claude AI rewrites the CV to match the job description, reordering and rephrasing content to maximize relevance. It never invents experience, skills, or metrics — only reshapes what's already there
3. **Generate PDF** — Sends the customized CV to [Reactive Resume](https://rxresu.me) via API, using a pre-configured template, and downloads the final PDF
4. **Extras** — Optionally generates a cover letter and an email introduction text, both tailored to the specific job

## Stack

- **Python** — core pipeline
- **Playwright** — headless browser for scraping job postings
- **Anthropic API (Claude)** — CV customization, cover letter, and email generation
- **Reactive Resume API** — PDF generation with consistent formatting

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

Create a `.env` file:

```env
ANTHROPIC_API_KEY=sk-ant-...
REACTIVE_RESUME_API_KEY=your-key
BASE_RESUME_ID=your-template-uuid
```

- `ANTHROPIC_API_KEY` — from [console.anthropic.com](https://console.anthropic.com) (API credits, separate from Claude Pro/Max subscription)
- `REACTIVE_RESUME_API_KEY` — from [rxresu.me](https://rxresu.me) > Settings > API Keys
- `BASE_RESUME_ID` — UUID of your template resume in Reactive Resume (visible in the editor URL)

## Usage

Two entry points depending on how you got the offer:

**From a URL** (LinkedIn or any career page):
```bash
python main.py
```
Paste the URL and the script scrapes the job data with Playwright.

**From pasted text** (WhatsApp, email, Telegram, or any site where scraping fails):
```bash
python main_texto.py
```
Paste the full offer text, finish with `FIN` on its own line. Claude extracts the title and company; if it can't, it asks you.

Both scripts then walk you through the same steps: confirm data, pick language, choose whether to generate a cover letter and email text, and get the PDF in `output/`.

**Base CV** (no customization, just the base CV as-is → PDF):
```bash
python generate_base_cv.py
```
Generates a clean ATS-friendly PDF directly from `cv_base.json`, without any Claude AI customization. Useful for talent databases or portals where a generic CV is enough.

## Output

```
output/
  Federico_Gewisgold-cv.pdf          # latest generated CV
  Federico_Gewisgold-cv_*.pdf        # archived previous versions
  Federico_Gewisgold-cover.txt       # latest cover letter
  Federico_Gewisgold-cover_*.txt     # archived previous versions
```

Each run archives the previous output with the company name and timestamp, so nothing gets overwritten.

## Cost

~$0.01-0.05 USD per application (Claude API usage). With $5 in API credits you can generate 100+ customized CVs.
