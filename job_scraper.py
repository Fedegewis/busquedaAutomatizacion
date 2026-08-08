import time
import re
from playwright.sync_api import sync_playwright


def scrape_job_url(url: str) -> dict:
    """Scrape job posting from URL. Returns dict with title, company, description."""
    is_linkedin = "linkedin.com" in url

    with sync_playwright() as p:
        # LinkedIn: visible browser (user may need to be logged in)
        browser = p.chromium.launch(headless=not is_linkedin, slow_mo=100)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)

            if is_linkedin:
                result = _extract_linkedin(page)
            else:
                result = _extract_generic(page)
        finally:
            browser.close()

    return result


def _extract_linkedin(page) -> dict:
    title, company, description = "", "", ""

    # Expand "See more" in the job description if present
    for selector in [
        'button[aria-label*="more description"]',
        'button.show-more-less-html__button',
        'button:has-text("Ver más")',
        'button:has-text("Show more")',
    ]:
        try:
            btn = page.query_selector(selector)
            if btn:
                btn.click()
                time.sleep(1)
                break
        except Exception:
            pass

    # Job title
    for selector in [
        "h1.top-card-layout__title",
        "h1.job-details-jobs-unified-top-card__job-title",
        "h1",
    ]:
        el = page.query_selector(selector)
        if el:
            title = el.inner_text().strip()
            break

    # Company
    for selector in [
        "a.topcard__org-name-link",
        ".job-details-jobs-unified-top-card__company-name a",
        ".jobs-unified-top-card__company-name",
    ]:
        el = page.query_selector(selector)
        if el:
            company = el.inner_text().strip()
            break

    # Description
    for selector in [
        ".description__text",
        ".jobs-description__content",
        ".jobs-description-content__text",
        "#job-details",
    ]:
        el = page.query_selector(selector)
        if el:
            description = el.inner_text().strip()
            break

    if not description:
        description = page.inner_text("body")[:6000]

    return {
        "title": title or "Software Developer",
        "company": company or "Empresa",
        "description": _clean_text(description),
        "url": page.url,
    }


def _extract_generic(page) -> dict:
    title = page.title() or ""
    company = ""
    if "|" in title:
        company, _, rest = title.partition("|")
        company = company.strip()
        title = rest.strip()
    description = ""

    # Try common job description containers
    for selector in [
        '[class*="job-description"]',
        '[class*="jobDescription"]',
        '[id*="job-description"]',
        '[class*="job-detail"]',
        "main article",
        "main",
        "article",
        "#content",
    ]:
        el = page.query_selector(selector)
        if el:
            text = el.inner_text().strip()
            if len(text) > len(description):
                description = text

    if not description or len(description) < 300:
        description = page.inner_text("body")

    return {
        "title": title,
        "company": company,
        "description": _clean_text(description[:6000]),
        "url": page.url,
    }


def _clean_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()
