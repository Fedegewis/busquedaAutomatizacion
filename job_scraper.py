import time
import re
from playwright.sync_api import sync_playwright

# Igual a MAX_JD_CHARS en cv_customizer.py: los requisitos suelen estar al final.
MAX_CHARS = 12000


def _is_linkedin_post(url: str) -> bool:
    return "linkedin.com" in url and (
        "/feed/update/" in url or "/posts/" in url
    )


def _is_linkedin(url: str) -> bool:
    return "linkedin.com" in url


def scrape_job_url(url: str) -> dict:
    """Scrape job posting from URL. Returns dict with title, company, description."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not _is_linkedin(url), slow_mo=100)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)

            if _is_linkedin_post(url):
                result = _extract_linkedin_post(page)
            elif _is_linkedin(url):
                result = _extract_linkedin_job(page)
            else:
                result = _extract_generic(page)
        finally:
            browser.close()

    return result


def _extract_linkedin_post(page) -> dict:
    """Extract job info from a LinkedIn feed post (not a job listing)."""

    # Detect login wall: LinkedIn redirected to signup/login instead of showing the post
    page_url = page.url.lower()
    page_title = (page.title() or "").lower()
    if any(kw in page_url for kw in ("/signup", "/login", "/uas/login")) or \
       any(kw in page_title for kw in ("registrarse", "sign up", "log in", "iniciar sesión")):
        raise RuntimeError(
            "Este post de LinkedIn no es público (requiere login). "
            "Abrilo en tu navegador, copiá el texto y pegalo manualmente."
        )

    # Dismiss login modal if present
    for selector in [
        'button[aria-label="Descartar"]',
        'button[aria-label="Dismiss"]',
        'dialog button.modal__dismiss',
    ]:
        try:
            btn = page.query_selector(selector)
            if btn and btn.is_visible():
                btn.click()
                time.sleep(0.5)
                break
        except Exception:
            pass

    # Click "ver más" / "see more" to expand truncated post
    for selector in [
        'button:has-text("ver más")',
        'button:has-text("see more")',
        'button:has-text("…ver más")',
        'button:has-text("…see more")',
    ]:
        try:
            btn = page.query_selector(selector)
            if btn and btn.is_visible():
                btn.click()
                time.sleep(1)
                break
        except Exception:
            pass

    # Extract the post body text from the article, excluding comments
    post_text = ""
    article = page.query_selector("main article")
    if article:
        # The post content is typically in a div/span before the social actions.
        # We get the article text and trim everything after reaction/comment counts.
        raw = article.inner_text().strip()
        post_text = _trim_linkedin_post_comments(raw)

    if not post_text or len(post_text) < 50:
        # Fallback: grab main text and trim
        raw = page.inner_text("main")
        post_text = _trim_linkedin_post_comments(raw)

    # Extract author from heading "Publicación de <Name>"
    author = ""
    heading = page.query_selector('h2, h1')
    if heading:
        h_text = heading.inner_text().strip()
        m = re.match(r"Publicación de (.+)", h_text)
        if not m:
            m = re.match(r"(.+?)['']s Post", h_text, re.IGNORECASE)
        if m:
            author = m.group(1).strip()

    # Try to extract company and title from the post text
    company = _guess_company_from_post(post_text, author)
    title = _guess_title_from_post(post_text)

    return {
        "title": title or "Oferta publicada en LinkedIn",
        "company": company or "Ver descripción",
        "description": _clean_text(post_text[:MAX_CHARS]),
        "url": page.url,
    }


def _trim_linkedin_post_comments(text: str) -> str:
    """Remove comments and social action buttons from LinkedIn post text."""
    # Cut at common markers that signal end of post content
    markers = [
        r"\n\d+ reacciones?\n",
        r"\n\d+ comentarios?\n",
        r"\nRecomendar\n",
        r"\nMe gusta\n",
        r"\n\d+ reactions?\n",
        r"\n\d+ comments?\n",
        r"\nLike\n",
    ]
    for pattern in markers:
        m = re.search(pattern, text)
        if m:
            text = text[:m.start()]
            break

    # Strip trailing reaction count (bare number at the end, e.g. "219")
    text = re.sub(r"\s*\n\d+\s*$", "", text)

    # Remove the author name/date header lines at the top.
    # Typical pattern: "Author Name\nN días\n" or "Author Name\nN días Editado\n"
    lines = text.split("\n")
    start = 0
    i = 0
    while i < min(6, len(lines)):
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        # Timestamp line (possibly with "Editado"/"Edited")
        if re.match(r"^\d+\s*(días?|horas?|min|h|d|sem|days?|hours?|semanas?)(\s+(Editado|Edited))?$", stripped, re.IGNORECASE):
            start = i + 1
            i += 1
            continue
        # Just "Editado" / "Edited" alone
        if stripped.lower() in ("editado", "edited"):
            start = i + 1
            i += 1
            continue
        # Author name: short line that isn't clearly post content
        if len(stripped) < 60 and not any(c in stripped for c in "📌🚀💼📩→•¡¿") and i < 3:
            # Peek ahead: if after skipping this + possible timestamp we find content, skip it
            start = i + 1
            i += 1
            continue
        break

    return "\n".join(lines[start:]).strip()


def _guess_company_from_post(text: str, author: str) -> str:
    """Try to find a company name in the post text."""
    # Common patterns: "En COMPANY estamos buscando", "para COMPANY", "at COMPANY"
    patterns = [
        r"[Ee]n\s+([A-Z][A-Za-z0-9\s&.]+?)\s+(?:estamos|buscamos|están)",
        r"para (?:trabajar (?:con|en) )?(?:una empresa |la empresa )?(?:de )?([A-Z][A-Za-z0-9\s&.]+?)(?:,|\.|$)",
        r"(?:at|for|with)\s+([A-Z][A-Za-z0-9\s&.]+?)(?:,|\.|$|\s+we)",
        r"(?:empresa|company)[:\s]+([A-Z][A-Za-z0-9\s&.]+?)(?:\n|,|\.)",
    ]
    for p in patterns:
        m = re.search(p, text[:1000])
        if m:
            candidate = m.group(1).strip()
            if 2 < len(candidate) < 50 and candidate != author:
                return candidate

    # Check for email domain as company hint (e.g. vanessa@wearetims.com)
    email_match = re.search(r"[\w.]+@([\w-]+)\.\w+", text)
    if email_match:
        domain = email_match.group(1)
        if domain not in ("gmail", "hotmail", "yahoo", "outlook", "live"):
            return domain.upper()

    return ""


_ROLE_KEYWORDS = re.compile(
    r"(?i)engineer|developer|architect|designer|analyst|manager|scientist|qa|devops|sre|lead|consultant|specialist|tech\s*lead|caio|cto"
)


def _guess_title_from_post(text: str) -> str:
    """Try to find a job title in the post text."""
    # Arrow-prefixed positions: "→ Systems & Research Engineers (4)"
    arrow_positions = re.findall(r"→\s*(.+?)\s*$", text, re.MULTILINE)
    if arrow_positions:
        titles = [re.sub(r"\s*\(\d+\)\s*$", "", t).strip() for t in arrow_positions]
        titles = [t for t in titles if len(t) > 5 and _ROLE_KEYWORDS.search(t)]
        if titles:
            if len(titles) == 1:
                return titles[0]
            return " / ".join(titles[:4])

    # Numbered positions: "1. Senior Software Engineer" (digit must be at line start or after emoji)
    positions = re.findall(
        r"(?:^|📌\s*)\d+[.)]\s*((?:Senior |Junior |Lead |Staff |Mid |Sr\.? |Jr\.? )?[A-Za-z\s/&]+?(?:Engineer(?:ing)?|Developer|Architect))",
        text,
        re.MULTILINE,
    )
    if positions:
        if len(positions) == 1:
            return positions[0].strip()
        return " / ".join(p.strip() for p in positions[:4])

    # Emoji-bullet positions: "🔹 Backend/Infra Engineer Senior — ..."
    # Capture up to em-dash, en-dash, " - " (spaced), or parenthesis
    bullet_lines = re.findall(r"[🔹🔸▪▫●○◆◇★☆✦✧•]\s*(.+?)(?:\s*(?:[—–]|\s-\s|\().*)?$", text, re.MULTILINE)
    if bullet_lines:
        titles = [t.strip() for t in bullet_lines if _ROLE_KEYWORDS.search(t) and len(t.strip()) > 5]
        if titles:
            if len(titles) == 1:
                return titles[0]
            return " / ".join(titles[:4])

    # Common title patterns
    patterns = [
        r"(?:buscamos|buscando|hiring|looking for)(?:\s+(?:un|una|a|an))?\s+([A-Z][A-Za-z\s/&]+?(?:Engineer|Developer|Architect|Designer|Analyst|Manager))",
        r"(?:vacante|position|role|puesto)[:\s]+([A-Z][A-Za-z\s/&]+?)(?:\n|$)",
    ]
    for p in patterns:
        m = re.search(p, text[:2000], re.IGNORECASE)
        if m:
            return m.group(1).strip()

    return ""


def _extract_linkedin_job(page) -> dict:
    """Extract from a standard LinkedIn job listing (/jobs/view/...)."""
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
        description = page.inner_text("body")[:MAX_CHARS]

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
        "description": _clean_text(description[:MAX_CHARS]),
        "url": page.url,
    }


def _clean_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()
