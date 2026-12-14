"""Chequeo ATS del PDF generado, sin llamar a ninguna API.

Lee el texto del PDF como lo haría un ATS y reporta:
  - cobertura de keywords de la oferta (cuáles aparecen y cuáles faltan)
  - cantidad de páginas
  - títulos de sección en el idioma correcto (y ninguno del otro idioma)
  - frases genéricas que suenan a IA y guiones largos

Requiere pypdf (pip install pypdf). Si no está, analiza el JSON del CV en su
lugar y omite los chequeos que dependen del PDF.
"""
import json
import re

from rxresume_downloader import SECTION_TITLES

# Jobscan recomienda ~75% de match; 65% ya suele funcionar.
TARGET_COVERAGE = 0.65

BANNED_PHRASES = [
    "results-driven", "proven track record", "demonstrated ability", "passionate",
    "proactive", "team player", "detail-oriented", "self-starter", "synergy",
    "cutting-edge", "seamless", "work autonomously", "orientado a resultados",
    "apasionado", "proactivo",
]


def build_report(pdf_path: str, cv_data: dict, keywords: list[str], language: str) -> str:
    text, pages = _pdf_text(pdf_path)
    source = "PDF"
    if text is None:
        text = json.dumps(cv_data, ensure_ascii=False)
        source = "JSON del CV (instalá pypdf para analizar el PDF)"

    lines = [f"  Fuente analizada: {source}"]

    if keywords:
        found = [k for k in keywords if _contains(text, k)]
        missing = [k for k in keywords if k not in found]
        ratio = len(found) / len(keywords)
        flag = "OK" if ratio >= TARGET_COVERAGE else "BAJO"
        lines.append(f"  Keywords de la oferta: {len(found)}/{len(keywords)} ({ratio:.0%}) [{flag}]")
        if missing:
            lines.append(f"    Faltan: {', '.join(missing)}")
            lines.append("    (Si alguna es real y no está en cv_base.json, agregala ahí; si no la tenés, está bien que falte.)")
    else:
        lines.append("  Keywords de la oferta: no disponibles")

    if pages is not None:
        flag = "OK" if pages == 1 else "AVISO: más de 1 página"
        lines.append(f"  Páginas: {pages} [{flag}]")

    if source == "PDF":
        expected = SECTION_TITLES.get(language, {})
        other = next((v for k, v in SECTION_TITLES.items() if k != language), {})
        heading_lines = {ln.strip().lower() for ln in text.splitlines()}
        missing_h = [t for t in ("summary", "experience", "education", "skills")
                     if expected.get(t) and expected[t].lower() not in heading_lines]
        wrong_h = [v for k, v in other.items()
                   if v.lower() in heading_lines and v.lower() != expected.get(k, "").lower()]
        if missing_h or wrong_h:
            if missing_h:
                lines.append(f"  Títulos: faltan {', '.join(expected[t] for t in missing_h)} [AVISO]")
            if wrong_h:
                lines.append(f"  Títulos en el otro idioma: {', '.join(wrong_h)} [AVISO]")
        else:
            lines.append(f"  Títulos de sección: en {language} [OK]")

    lower = text.lower()
    cliches = [p for p in BANNED_PHRASES if p in lower]
    if cliches:
        lines.append(f"  Frases genéricas: {', '.join(cliches)} [AVISO]")
    if "—" in text:
        lines.append("  Hay guiones largos (—), uno de los rasgos típicos de texto generado por IA [AVISO]")

    return "\n".join(lines)


def _pdf_text(pdf_path: str):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, None
    try:
        reader = PdfReader(pdf_path)
        return "\n".join(page.extract_text() or "" for page in reader.pages), len(reader.pages)
    except Exception as e:
        print(f"  [aviso] No pude leer el PDF para el reporte ATS: {e}")
        return None, None


def _normalize(s: str) -> str:
    """minúsculas; '.', '-', '/', '_' se eliminan ('Node.js'→'nodejs',
    'CI/CD'→'cicd'); el resto de la puntuación pasa a espacio. '+' y '#' se
    conservan por C++ / C#."""
    s = s.lower()
    s = re.sub(r"[.\-/_]", "", s)
    s = re.sub(r"[^\w+#áéíóúñü]+", " ", s)
    return f" {s.strip()} "


def _contains(text: str, keyword: str) -> bool:
    kw = _normalize(keyword).strip()
    if not kw:
        return False
    pattern = r"(?<![\w+#])" + r"\s+".join(re.escape(part) for part in kw.split()) + r"(?:s|es)?(?![\w+#])"
    return re.search(pattern, _normalize(text)) is not None
