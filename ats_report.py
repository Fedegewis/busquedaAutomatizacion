"""Chequeo ATS del PDF generado, sin llamar a ninguna API.

Lee el texto del PDF como lo haría un ATS y reporta:
  - cobertura de keywords de la oferta: literales, con otra forma (IA /
    Inteligencia Artificial), omitidas aunque están en el CV base, y las que
    directamente no están en el CV base
  - cantidad de páginas
  - títulos de sección en el idioma correcto (y ninguno del otro idioma)
  - frases genéricas que suenan a IA y guiones largos

Requiere pypdf (pip install pypdf). Si no está, analiza el JSON del CV en su
lugar y omite los chequeos que dependen del PDF.
"""
import json
import re
import unicodedata

from rxresume_downloader import SECTION_TITLES

# Jobscan recomienda ~75% de match; 65% ya suele funcionar.
TARGET_COVERAGE = 0.65

BANNED_PHRASES = [
    "results-driven", "proven track record", "demonstrated ability", "passionate",
    "proactive", "team player", "detail-oriented", "self-starter", "synergy",
    "cutting-edge", "seamless", "work autonomously", "orientado a resultados",
    "apasionado", "proactivo",
]


def build_report(pdf_path: str, cv_data: dict, keywords: list[dict], language: str) -> str:
    text, pages = _pdf_text(pdf_path)
    source = "PDF"
    if text is None:
        text = json.dumps(cv_data, ensure_ascii=False)
        source = "JSON del CV (instalá pypdf para analizar el PDF)"

    lines = [f"  Fuente analizada: {source}"]

    if keywords:
        lines += _keyword_lines(text, keywords)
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


def _keyword_lines(text: str, keywords: list[dict]) -> list[str]:
    literal, variant, omitted, absent = [], [], [], []
    for kw in keywords:
        term = kw["term"]
        if contains(text, term):
            literal.append(term)
            continue
        form = next((f for f in forms(kw) if contains(text, f)), None)
        if form:
            variant.append(f"{term} (como '{form}')")
        elif kw.get("evidence"):
            omitted.append(f"{term} (CV base: '{kw['evidence']}')")
        else:
            absent.append(term)

    total = len(keywords)
    found = len(literal) + len(variant)
    ceiling = found + len(omitted)
    flag = "OK" if found / total >= TARGET_COVERAGE else "BAJO"
    lines = [f"  Keywords de la oferta: {found}/{total} ({found / total:.0%}) [{flag}]"]
    if literal:
        lines.append(f"    Presentes: {', '.join(literal)}")
    if variant:
        lines.append(f"    Presentes con otra forma: {', '.join(variant)}")
    if omitted:
        lines.append(f"    Están en tu CV base pero no quedaron en este CV: {', '.join(omitted)}")
    if absent:
        lines.append(f"    No están en cv_base.json: {', '.join(absent)}")
        lines.append("    (Si alguna es real, agregala a cv_base.json; si no la tenés, está bien que falte.)")
    if ceiling / total < TARGET_COVERAGE:
        lines.append(f"  Máximo posible con tu CV base actual: {ceiling}/{total} ({ceiling / total:.0%}). "
                     "La oferta pide cosas que tu CV no tiene; regenerarlo no lo va a cambiar.")
    return lines


def forms(kw: dict) -> list[str]:
    """Todas las formas de una keyword: el término, sus alias y las dos partes
    de 'WebdriverIO (WDIO)'."""
    result = [kw["term"], *kw.get("aliases", [])]
    m = re.fullmatch(r"\s*(.+?)\s*\(([^()]+)\)\s*", kw["term"])
    if m:
        result += [m.group(1), m.group(2)]
    return result


def _fold(s: str) -> str:
    """minúsculas y sin tildes."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def contains_quote(text: str, quote: str) -> bool:
    """True si `quote` aparece textual en `text` (ignora puntuación y tildes)."""
    words = [" ".join(re.findall(r"[\w+#]+", _fold(s))) for s in (quote, text)]
    return bool(words[0]) and f" {words[0]} " in f" {words[1]} "


def contains(text: str, keyword: str) -> bool:
    """Busca la keyword como palabra completa, tolerando plurales y separadores:
    'Node.js' = 'NodeJS' = 'Node JS', 'CI/CD' = 'CI-CD', 'API REST' = 'APIs REST'.
    '+' y '#' cuentan como parte de la palabra por C++ / C#."""
    text, keyword = _fold(text), _fold(keyword)
    # Segunda pasada sin separadores: keyword 'NodeJS' contra texto 'Node.js'.
    return _search(text, keyword) or _search(re.sub(r"[.\-/_]", "", text), keyword)


def _search(text: str, keyword: str) -> bool:
    parts = re.findall(r"[\w+#]+", keyword.replace("_", " "))
    if not parts:
        return False
    words = []
    for part in parts:
        if len(part) >= 4 and part.endswith("s") and not part.endswith("ss"):
            part = part[:-1]
        words.append(re.escape(part) + r"(?:s|es)?")
    pattern = r"(?<![\w+#])" + r"[\s.\-/_()]*".join(words) + r"(?![\w+#])"
    return re.search(pattern, text) is not None
