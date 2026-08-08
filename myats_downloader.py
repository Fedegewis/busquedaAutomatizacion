import json
import re
import time
from datetime import date
from pathlib import Path
from playwright.sync_api import sync_playwright

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

MYATS_URL = "https://myats.xyz/"
MYATS_SETTINGS = {"color": "#4f46e5", "fontSize": 11, "template": "Moderno"}


def download_cv_pdf(cv_data: dict, job_info: dict) -> str:
    company = _slugify(job_info.get("company", "empresa"))
    title = _slugify(job_info.get("title", "posicion"))[:30]
    today = date.today().isoformat()
    filename = f"{company}_{title}_{today}.pdf"
    output_path = OUTPUT_DIR / filename

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        # Navigate and inject data before the app initializes
        page.goto(MYATS_URL, wait_until="domcontentloaded")
        time.sleep(1)

        _inject_data(page, cv_data)

        # Reload so the Vue/React app picks up the localStorage data
        page.reload(wait_until="networkidle")
        time.sleep(2)

        # Dismiss language modal if it appears
        _dismiss_modal(page)

        # Click Download PDF and capture the file
        _click_download(page, output_path)

        browser.close()

    print(f"  Guardado en: {output_path}")
    return str(output_path)


def _inject_data(page, cv_data: dict) -> None:
    page.evaluate(
        """([data, settings]) => {
            localStorage.setItem('resume-data', JSON.stringify(data));
            localStorage.setItem('resume-settings', JSON.stringify(settings));
            localStorage.setItem('resume-lang', '"en"');
        }""",
        [cv_data, MYATS_SETTINGS],
    )


def _dismiss_modal(page) -> None:
    for text in ["Español", "English"]:
        try:
            btn = page.get_by_role("button", name=text).first
            if btn.is_visible(timeout=2000):
                btn.click()
                time.sleep(1)
                return
        except Exception:
            pass


def _click_download(page, output_path: Path) -> None:
    # The site may generate the PDF as a download or open it in a new tab
    try:
        with page.expect_download(timeout=20000) as dl_info:
            page.locator('button:has-text("Download PDF")').first.click(timeout=10000)
        download = dl_info.value
        download.save_as(str(output_path))
    except Exception:
        # Fallback: try via keyboard shortcut or alternative button
        page.locator('[class*="download"], [class*="Download"]').first.click()
        time.sleep(3)
        # If still no download, use Playwright PDF export of the preview iframe/element
        page.pdf(path=str(output_path))


def _slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    return text
