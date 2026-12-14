"""Entrada por texto pegado (WhatsApp, mail, sitios que bloquean el scraping).
Claude extrae título y empresa del texto y después corre el pipeline."""
import json
import re

import pipeline

pipeline.require_env()

import llm  # noqa: E402


def main():
    pipeline.banner("modo texto")
    print("Pegá el texto de la oferta (puede ser varias líneas).")
    print("Cuando termines, escribí FIN en una línea sola y apretá Enter.\n")

    description = _multiline_input()
    if not description.strip():
        print("Texto vacío. Saliendo.")
        return

    print("\n[1/4] Extrayendo título y empresa del texto...")
    try:
        meta = _extract_meta(description)
    except Exception as e:
        print(f"No pude extraer automáticamente ({e}). Pedí los datos manualmente.")
        meta = {"title": "", "company": ""}

    title = meta.get("title") or input("Título del puesto: ").strip()
    company = meta.get("company") or input("Empresa (dejá vacío si no sabés): ").strip()

    pipeline.run({
        "title": title,
        "company": company or "N/A",
        "description": description,
        "url": "",
    })


def _extract_meta(description: str) -> dict:
    """Usa Claude para extraer título y empresa de un texto de oferta."""
    prompt = (
        "Del siguiente texto de una oferta laboral, extraé el título del puesto "
        "y la empresa (si aparece). Si la empresa no aparece explícitamente, "
        "devolvé string vacío en company. Respondé SOLO con JSON válido con las "
        'claves "title" y "company".\n\n'
        f"TEXTO:\n{description}"
    )
    text = llm.ask([{"role": "user", "content": prompt}], max_tokens=2000, label="Extracción")
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no se encontró JSON en la respuesta")
    data = json.loads(match.group(0))
    return {
        "title": (data.get("title") or "").strip(),
        "company": (data.get("company") or "").strip(),
    }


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
