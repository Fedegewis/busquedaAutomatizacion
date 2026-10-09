import os
import sys
import json
import re
from dotenv import load_dotenv

load_dotenv()

if not os.getenv("ANTHROPIC_API_KEY"):
    print("ERROR: Falta la variable ANTHROPIC_API_KEY en el archivo .env")
    print("Creá el archivo .env con: ANTHROPIC_API_KEY=sk-ant-...")
    sys.exit(1)

from anthropic import Anthropic
from cv_customizer import customize_cv, generate_email_intro
from rxresume_downloader import download_cv_pdf
from cover_letter import generate_cover_letter

client = Anthropic()


def main():
    print("=" * 50)
    print("   Job Application CV Automator (modo texto)")
    print("=" * 50)
    print()
    print("Pegá el texto de la oferta (puede ser varias líneas).")
    print("Cuando termines, escribí FIN en una línea sola y apretá Enter.\n")

    description = _multiline_input()
    if not description.strip():
        print("Texto vacío. Saliendo.")
        return

    # ── 1. Extracción de título/empresa con Claude ────────
    print("\n[1/3] Extrayendo título y empresa del texto...")
    try:
        meta = _extract_meta(description)
    except Exception as e:
        print(f"No pude extraer automáticamente ({e}). Pedí los datos manualmente.")
        meta = {"title": "", "company": ""}

    title = meta.get("title") or input("Título del puesto: ").strip()
    company = meta.get("company") or input("Empresa (dejá vacío si no sabés): ").strip()

    job_info = {
        "title": title,
        "company": company or "N/A",
        "description": description,
        "url": "",
    }

    print(f"\n  Oferta: {job_info['title']} @ {job_info['company']}")
    print(f"  Descripción ({len(description)} chars)")

    if not _confirm("\n¿Los datos están bien? ¿Customizamos el CV?"):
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
        print(f"\n[4/{total_steps}] Generando cover letter...")
        try:
            cover_path = generate_cover_letter(job_info)
        except Exception as e:
            print(f"Error al generar cover letter: {e}")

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


def _extract_meta(description: str) -> dict:
    """Usa Claude para extraer título y empresa de un texto de oferta."""
    prompt = (
        "Del siguiente texto de una oferta laboral, extraé el título del puesto "
        "y la empresa (si aparece). Si la empresa no aparece explícitamente, "
        "devolvé string vacío en company. Respondé SOLO con JSON válido con las "
        'claves "title" y "company".\n\n'
        f"TEXTO:\n{description}"
    )
    resp = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    text = ""
    for block in resp.content:
        if getattr(block, "type", None) == "text" or hasattr(block, "text"):
            try:
                text = block.text.strip()
                if text:
                    break
            except AttributeError:
                continue
    if not text:
        raise ValueError("respuesta sin bloque de texto")
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no se encontró JSON en la respuesta")
    data = json.loads(match.group(0))
    return {
        "title": (data.get("title") or "").strip(),
        "company": (data.get("company") or "").strip(),
    }


def _choose_language(job_info: dict) -> str:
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


def _multiline_input() -> str:
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip().upper() == "FIN":
            break
        lines.append(line)
    return "\n".join(lines)


if __name__ == "__main__":
    main()
