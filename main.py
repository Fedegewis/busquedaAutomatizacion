import os
import sys
from dotenv import load_dotenv

load_dotenv()

if not os.getenv("ANTHROPIC_API_KEY"):
    print("ERROR: Falta la variable ANTHROPIC_API_KEY en el archivo .env")
    print("Creá el archivo .env con: ANTHROPIC_API_KEY=sk-ant-...")
    sys.exit(1)

from job_scraper import scrape_job_url
from cv_customizer import customize_cv, generate_email_intro
from rxresume_downloader import download_cv_pdf
from cover_letter import generate_cover_letter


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

    lang_choice = _choose_language(job_info)
    job_info["lang_override"] = lang_choice

    want_cover = _confirm("¿Generamos también una cover letter para esta oferta?")
    want_email = _confirm("¿Lo vas a enviar por mail? (te armo el texto de presentación)")

    total_steps = 3 + (1 if want_cover else 0)

    # ── 2. Customización con Claude ───────────────────────
    print(f"\n[2/{total_steps}] Customizando CV con Claude...")
    try:
        customized = customize_cv(job_info)
        print(f"  Summary generado: {customized['personalInfo']['summary'][:80]}...")
        print(f"  Proyectos seleccionados: {len(customized.get('projects', []))}")
    except Exception as e:
        print(f"Error en customización: {e}")
        return

    # ── 3. Descarga del PDF ───────────────────────────────
    print(f"\n[3/{total_steps}] Generando PDF vía Reactive Resume...")
    try:
        pdf_path = download_cv_pdf(customized, job_info)
    except Exception as e:
        print(f"Error al descargar PDF: {e}")
        return

    cover_path = None
    if want_cover:
        # ── 4. Cover letter ───────────────────────────────
        print(f"\n[4/{total_steps}] Generando cover letter...")
        try:
            cover_path = generate_cover_letter(job_info)
        except Exception as e:
            print(f"Error al generar cover letter: {e}")
            # No abortamos: el CV ya se generó, la cover es opcional.

    email_text = None
    if want_email:
        print("\nGenerando texto de presentación para el mail...")
        try:
            email_text = generate_email_intro(job_info)
        except Exception as e:
            print(f"Error al generar texto del mail: {e}")

    print("\n" + "=" * 50)
    print(f"  CV listo: {pdf_path}")
    if cover_path:
        print(f"  Cover letter: {cover_path}")
    print("=" * 50)

    if email_text:
        print("\n" + "─" * 50)
        print("  TEXTO PARA EL MAIL (copiá y pegá):")
        print("─" * 50)
        print(email_text)
        print("─" * 50)


def _choose_language(job_info: dict) -> str:
    """Ask the user which language the CV should be in."""
    from cv_customizer import _detect_english
    is_english = _detect_english(job_info.get("title", ""), job_info.get("description", ""))
    detected = "English" if is_english else "Spanish"

    print(f"\n  Idioma detectado de la oferta: {detected}")
    print("  1) English")
    print("  2) Español")
    print(f"  Enter) Usar detectado ({detected})")
    choice = input("  ¿En qué idioma querés el CV? ").strip()

    if choice == "1":
        return "English"
    elif choice == "2":
        return "Spanish"
    return detected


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
