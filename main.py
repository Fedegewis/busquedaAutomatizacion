import os
import sys
from dotenv import load_dotenv

load_dotenv()

if not os.getenv("ANTHROPIC_API_KEY"):
    print("ERROR: Falta la variable ANTHROPIC_API_KEY en el archivo .env")
    print("Creá el archivo .env con: ANTHROPIC_API_KEY=sk-ant-...")
    sys.exit(1)

from job_scraper import scrape_job_url
from cv_customizer import customize_cv
from myats_downloader import download_cv_pdf


def main():
    print("=" * 50)
    print("   Job Application CV Automator")
    print("=" * 50)
    print()

    url = input("URL de la oferta (LinkedIn o empresa): ").strip()
    if not url:
        print("URL vacía. Saliendo.")
        return

    # ── 1. Scraping ──────────────────────────────────────
    print("\n[1/3] Scrapeando oferta...")
    try:
        job_info = scrape_job_url(url)
    except Exception as e:
        print(f"Error al scrapear: {e}")
        print("Ingresá la descripción manualmente:")
        job_info = {
            "title": input("Título del puesto: ").strip(),
            "company": input("Empresa: ").strip(),
            "description": _multiline_input("Pegá la descripción (Enter vacío para terminar):"),
            "url": url,
        }

    print(f"\n  Oferta: {job_info['title']} @ {job_info['company']}")
    print(f"  Descripción ({len(job_info['description'])} chars capturados)")

    if not _confirm("\n¿La oferta está bien? ¿Customizamos el CV?"):
        return

    # ── 2. Customización con Claude ───────────────────────
    print("\n[2/3] Customizando CV con Claude...")
    try:
        customized = customize_cv(job_info)
        print(f"  Summary generado: {customized['personalInfo']['summary'][:80]}...")
        print(f"  Proyectos seleccionados: {len(customized.get('projects', []))}")
    except Exception as e:
        print(f"Error en customización: {e}")
        return

    # ── 3. Descarga del PDF ───────────────────────────────
    print("\n[3/3] Abriendo myats.xyz y descargando PDF...")
    print("  (se abrirá una ventana del browser — esperá que cierre sola)")
    try:
        pdf_path = download_cv_pdf(customized, job_info)
    except Exception as e:
        print(f"Error al descargar PDF: {e}")
        return

    print("\n" + "=" * 50)
    print(f"  CV listo: {pdf_path}")
    print("=" * 50)


def _confirm(msg: str) -> bool:
    resp = input(f"{msg} (s/n): ").strip().lower()
    return resp in ("s", "si", "sí", "y", "yes", "")


def _multiline_input(prompt: str) -> str:
    print(prompt)
    lines = []
    while True:
        line = input()
        if line == "":
            if lines:
                break
        else:
            lines.append(line)
    return "\n".join(lines)


if __name__ == "__main__":
    main()
