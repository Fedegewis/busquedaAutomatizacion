"""Flujo compartido por main.py (URL) y main_texto.py (texto pegado):
confirmar oferta → elegir idioma → customizar CV → PDF → reporte ATS →
cover letter / mail opcionales."""
import os
import sys

from dotenv import load_dotenv


def require_env() -> None:
    load_dotenv()
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ERROR: Falta la variable ANTHROPIC_API_KEY en el archivo .env")
        print("Creá el archivo .env con: ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)


def run(job_info: dict) -> None:
    # Imports acá para que require_env() corra antes de crear el cliente.
    from ats_report import build_report
    from cover_letter import generate_cover_letter
    from cv_customizer import customize_cv, generate_email_intro
    from rxresume_downloader import download_cv_pdf

    print(f"\n  Oferta: {job_info['title']} @ {job_info['company']}")
    print(f"  Descripción ({len(job_info['description'])} chars)")

    if not confirm("\n¿Los datos están bien? ¿Customizamos el CV?"):
        return

    language = choose_language(job_info)
    job_info["lang_override"] = language

    want_cover = confirm("¿Generamos también una cover letter para esta oferta?")
    want_email = confirm("¿Lo vas a enviar por mail? (te armo el texto de presentación)")
    total = 4 + (1 if want_cover else 0)

    print(f"\n[2/{total}] Customizando CV con Claude...")
    try:
        customized, keywords = customize_cv(job_info)
        print(f"  Headline: {customized['personalInfo'].get('profession', '')}")
        print(f"  Summary: {customized['personalInfo'].get('summary', '')[:80]}...")
    except Exception as e:
        print(f"Error en customización: {e}")
        return

    print(f"\n[3/{total}] Generando PDF vía Reactive Resume...")
    try:
        pdf_path = download_cv_pdf(customized, job_info, language)
    except Exception as e:
        print(f"Error al generar el PDF: {e}")
        return

    print(f"\n[4/{total}] Chequeo ATS del PDF...")
    try:
        print(build_report(pdf_path, customized, keywords, language))
    except Exception as e:
        print(f"  [aviso] No se pudo generar el reporte ATS: {e}")

    cover_path = None
    if want_cover:
        print(f"\n[5/{total}] Generando cover letter...")
        try:
            cover_path = generate_cover_letter(job_info)
        except Exception as e:
            print(f"Error al generar cover letter: {e}")  # el CV ya está; seguimos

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


def choose_language(job_info: dict) -> str:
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
    if choice == "2":
        return "Spanish"
    return detected


def confirm(msg: str) -> bool:
    resp = input(f"{msg} (s/n): ").strip().lower()
    return resp in ("s", "si", "sí", "y", "yes", "")


def banner(subtitle: str = "") -> None:
    print("=" * 50)
    print(f"   Job Application CV Automator{f' ({subtitle})' if subtitle else ''}")
    print("=" * 50)
    print()
