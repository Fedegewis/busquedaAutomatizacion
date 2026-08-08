# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A CLI tool that automates customizing a CV (résumé) for a specific job posting: scrape the job offer → have Claude rewrite the CV to match it → generate a PDF. It exists to replace Federico's manual process of copy-pasting into ChatGPT and a CV builder site for every application.

The tool does **not** submit or send the CV anywhere — it only produces a PDF in `output/`. The user still applies manually wherever the job is posted.

## Commands

```bash
# Setup
pip install -r requirements.txt
playwright install chromium

# Run
python main.py
```

There is no test suite, linter, or build step in this repo — it's a small script-based CLI.

### Required environment

Create a `.env` file (gitignored) with:
```
ANTHROPIC_API_KEY=sk-ant-api03-...
```
Get this from console.anthropic.com → API Keys. Note: a Claude.ai Pro/Max subscription does **not** cover this — API usage is billed separately from console.anthropic.com credits. `main.py` checks for this var on startup and exits with an instructional message if it's missing.

## Architecture

Three-stage pipeline, run sequentially from `main.py`, each stage independent and swappable:

1. **`job_scraper.py`** — Playwright scrapes the job posting from a URL and returns `{title, company, description, url}`. Has two code paths: `_extract_linkedin()` (visible browser, since LinkedIn may require the user to be logged in — `headless=False` when `linkedin.com` is in the URL) and `_extract_generic()` (headless, tries a list of common CSS selectors for job-description containers, falls back to full page text). `_extract_generic()` also derives `company` by splitting `page.title()` on `|` (e.g. "Zemsania | Developer Java...") — sites whose `<title>` doesn't use that separator will get an empty `company`.

2. **`cv_customizer.py`** — sends `cv_base.json` (the ground-truth CV) plus the scraped job info to Claude (`claude-sonnet-5`), instructed to *only* re-emphasize/reorder/reword existing content — never invent experience, skills, or dates. Returns a JSON object matching the same schema as `cv_base.json`. Retries once with a corrective follow-up message if the model's output doesn't parse as JSON.

3. **`myats_downloader.py`** — takes the customized CV JSON and produces the final PDF. **Currently broken**: it works by writing the CV into `localStorage['resume-data']` on myats.xyz and reloading, but the current myats.xyz build crashes on that reload path (`Cannot read properties of undefined (reading 'templateModerno')` — confirmed to be a bug in their site, reproducible even with minimal/empty data, not something fixable from our side). This module is slated to be rewritten against the [Reactive Resume](https://rxresu.me) API instead (`POST /resumes/import` with the CV mapped into their `ResumeData` schema, then `GET /resumes/{id}/pdf`) — see `PROXIMOS_PASOS.txt` for the migration plan and required schema mapping (their format uses `basics.name` / `sections.experience.items[]` etc., not `personalInfo.fullName` / `experience[]`).

**Data flow / source of truth:** `cv_base.json` is Federico's complete CV and must never be modified by the customization step — it's the input `cv_customizer.py` reads and adapts per job, not something the pipeline writes back to. Its shape (`personalInfo`, `experience[]`, `education[]`, `projects[]`, `skills[]`, `languages[]`, `certifications[]`, `references[]`) is the schema `cv_customizer.py`'s prompt and JSON-parsing logic are built around; changing it requires updating the prompt's `SCHEMA` constant in `cv_customizer.py` to match.

`main.py` orchestrates the three stages with manual confirmation between scraping and customization, and falls back to interactive manual entry (`_multiline_input`) if scraping raises an exception.
