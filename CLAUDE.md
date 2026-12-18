# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A CLI tool that automates customizing a CV (résumé) for a specific job posting: get the job offer → have Claude rewrite the CV to match it → generate an ATS-friendly PDF → check it. It exists to replace Federico's manual process of copy-pasting into ChatGPT and a CV builder site for every application.

The tool does **not** submit or send the CV anywhere — it only produces files in `output/`. The user still applies manually wherever the job is posted.

## Commands

```bash
# Setup
pip install -r requirements.txt
playwright install chromium

# Run
python main.py            # job offer from a URL (scraped with Playwright)
python main_texto.py      # job offer pasted as text (ends with FIN)
python generate_base_cv.py  # cv_base.json as-is → PDF, no customization
```

There is no test suite, linter, or build step in this repo — it's a small script-based CLI.

### Required environment

`.env` (gitignored), see `.env.example`:
```
ANTHROPIC_API_KEY=sk-ant-api03-...
REACTIVE_RESUME_API_KEY=...
BASE_RESUME_ID=<uuid of the template resume in rxresu.me>
CLAUDE_MODEL=            # optional, defaults to claude-opus-5-5
KEEP_GENERATED_RESUME=   # optional, 1 keeps the temporary copy in rxresu.me
```
The Anthropic key comes from console.anthropic.com (API credits are billed separately from a Claude.ai Pro/Max subscription).

## Architecture

`main.py` / `main_texto.py` only obtain the job offer (`{title, company, description, url}`) and hand it to `pipeline.run()`, which does: confirm → choose language → customize → PDF → ATS report → optional cover letter / email text.

1. **`job_scraper.py`** — Playwright scrapes the posting. LinkedIn job pages and LinkedIn feed posts use a visible browser (may need login); other sites run headless, try common job-description selectors, and fall back to page text. `company` for generic sites comes from splitting `page.title()` on `|`, so it's empty when the title has no separator. Descriptions are capped at 12000 chars (same as `MAX_JD_CHARS`).

2. **`cv_customizer.py`** — sends `cv_base.json` plus the full job description (up to 12000 chars) to Claude via `llm.py`. Claude may only re-emphasize, reorder and reword existing content — never invent experience, skills, metrics or dates. The headline (`personalInfo.profession`) must be one of `personalInfo.headlineOptions`; `_enforce_invariants()` enforces that plus contact data and project links in code. Claude also returns `_ats.jdKeywords` (key terms of the offer as `{term, aliases, evidence}`; `_clean_keywords()` drops terms not in the offer and evidence that isn't a verbatim quote of the base CV), which is popped off the CV and used only for the ATS report. `customize_cv()` returns `(cv, keywords)`.

3. **`rxresume_downloader.py`** — produces the PDF through the Reactive Resume API: duplicates the user's template resume (`BASE_RESUME_ID`), merges the CV into the copy, downloads `/pdf`, deletes the copy. On the copy only, it also sets `metadata.page.locale` (`en-US`/`es-ES`), explicit section titles per language, item `dates` (which is what the renderer uses for dates) and section order (Experience → Projects → Education). LinkedIn/GitHub/website go as plain-text URLs in the contact line so an ATS can read them. The template's colors/fonts/margins are never touched.

4. **`ats_report.py`** — no API calls. Extracts the PDF text with pypdf and reports keyword coverage (literal, via alias, in the base CV but omitted, not in the base CV, and the maximum reachable without inventing), page count, section-heading language, generic "AI-sounding" phrases and em dashes.

Support modules: `llm.py` (single place for model choice, the call, refusal / max_tokens handling and cost printout), `output_utils.py` (archiving previous outputs with a `.meta.json` sidecar), `cover_letter.py` (optional cover letter, same no-invention rules).

**Data flow / source of truth:** `cv_base.json` is Federico's complete CV and must never be modified by the pipeline — it's the input that gets adapted per job. Its shape (`personalInfo` incl. `headlineOptions`, `experience[]`, `education[]`, `projects[]`, `skills[]`, `languages[]`, `certifications[]`, `references[]`) is what `cv_customizer.py`'s `SCHEMA` and `rxresume_downloader._merge_cv_into_resume()` are built around; changing it requires updating both.
