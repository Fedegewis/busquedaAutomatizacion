"""Genera una cover letter en texto plano para una oferta específica, usando
el mismo CV base que `cv_customizer.py` como fuente de verdad. Las mismas
reglas anti-invención aplican: no inventa experiencia, herramientas ni
métricas que no estén en el CV.

Salida: output/Federico_Gewisgold-cover.txt (el más reciente).
Los anteriores se archivan como _<empresa>_<timestamp>.txt usando un sidecar
.meta.json para preservar la empresa correcta del cover viejo.
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

from anthropic import Anthropic

client = Anthropic()

CV_BASE = json.loads(Path("cv_base.json").read_text(encoding="utf-8"))
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
META_DIR = OUTPUT_DIR / ".meta"
META_DIR.mkdir(exist_ok=True)


def generate_cover_letter(job_info: dict) -> str:
    """Genera el texto de la cover letter y lo guarda en output/. Devuelve
    la ruta del archivo generado."""
    cv_json = json.dumps(CV_BASE, ensure_ascii=False, indent=2)

    lang_override = job_info.get("lang_override")
    lang_instruction = (
        f"Write the cover letter in {lang_override}. This is non-negotiable."
        if lang_override
        else "Detectá el idioma de la oferta y escribí la carta en ese idioma (español o inglés)."
    )

    prompt = f"""Sos un writer de cover letters senior para roles tech. Escribí una cover letter para esta oferta específica, en base al CV.

REGLAS INVIOLABLES:
1. NO INVENTAR experiencia, tecnologías, empresas, títulos, proyectos, métricas ni logros. Si la oferta pide algo que no está en el CV, NO lo menciones.
2. NO inflar seniority. Nada de "Senior/Lead/Staff/Architect" si no es real.
3. NO agregar sustantivos técnicos, siglas ni patrones (retries, circuit breakers, RAG, event-driven, agentes, observabilidad, resiliencia, idempotencia, etc.) que no estén literales en el CV base — aunque el JD los mencione y sea plausible que los haya hecho.
4. NO usar placeholders tipo "[X%]", "[X APIs]", "[TBD]". Si no hay número real en el CV, el párrafo va cualitativo.
5. NO copiar frases textuales largas del CV. Reformulá con naturalidad.
6. {lang_instruction} Nombres propios no se traducen.
7. Devolvé SOLO el texto de la cover letter, sin markdown, sin encabezados tipo "Cover Letter:", sin comentarios previos ni posteriores.

FORMATO:
- Encabezado con fecha en el idioma detectado y el nombre de la empresa.
- Saludo neutro ("Estimado equipo de {{empresa}}" / "Dear {{empresa}} team") — nunca inventes el nombre de un reclutador.
- 3 párrafos, ~250-350 palabras totales:
  1. Apertura: quién soy (rol + años reales del CV base), por qué me interesa este puesto específicamente (referí 1-2 detalles concretos del JD).
  2. Match: 2-3 puntos donde mi experiencia real (con proyectos/empresas del CV) conecta con lo que la oferta pide. Si hay gaps, no los tapes con humo — reencuadrá capacidades adyacentes reales sin decir "tengo experiencia en Y".
  3. Cierre: valor concreto que podría aportar + disponibilidad para conversar. Sin adulación vacía.
- Firma con el nombre completo del CV.

TONO: profesional, directo, sin hedging ("quizás", "podría intentar"), sin adjetivos vacíos ("apasionado", "proactivo", "team player"), sin exagerar. Registro humano, no robótico.

SELF-CHECK antes de devolver:
- ¿Mencioné alguna tech/herramienta/patrón que no esté en el CV base? → sacala.
- ¿Inflé seniority o inventé métricas? → corregí.
- ¿Hay corchetes [X...] o placeholders? → reescribí cualitativo.
- ¿Suena natural o suena a template?

CV BASE:
{cv_json}

OFERTA:
Título: {job_info.get("title", "")}
Empresa: {job_info.get("company", "")}
URL: {job_info.get("url", "")}

Descripción:
{job_info.get("description", "")[:2500]}
"""

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )

    text = _extract_text(response).strip()
    # Por si igual devuelve fences a pesar de la regla #7
    text = re.sub(r"^```(?:\w+)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    company_slug = _slugify(job_info.get("company", "empresa"))
    output_path = OUTPUT_DIR / "Federico_Gewisgold-cover.txt"
    _archive_existing(output_path)
    output_path.write_text(text, encoding="utf-8")
    _write_meta(output_path, company_slug)

    total_in, total_out = response.usage.input_tokens, response.usage.output_tokens
    cost = (total_in / 1_000_000) * 1.0 + (total_out / 1_000_000) * 5.0
    print(f"  Tokens: {total_in} in / {total_out} out — Costo: ${cost:.4f} USD")
    print(f"  Cover letter guardada en: {output_path}")
    return str(output_path)


def _extract_text(response) -> str:
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


# ── Archivado con sidecar (mismo patrón que rxresume_downloader) ────────────

def _archive_existing(output_path: Path) -> None:
    if not output_path.exists():
        return
    meta_path = _meta_path(output_path)
    old_company, old_stamp = _read_meta(meta_path)
    if not old_stamp:
        try:
            mtime = datetime.fromtimestamp(output_path.stat().st_mtime)
            old_stamp = mtime.strftime("%Y-%m-%d_%H%M")
        except Exception:
            old_stamp = date.today().isoformat()
    if not old_company:
        old_company = "anterior"
    stem = output_path.stem
    suffix = output_path.suffix
    archived = output_path.with_name(f"{stem}_{old_company}_{old_stamp}{suffix}")
    counter = 2
    while archived.exists():
        archived = output_path.with_name(f"{stem}_{old_company}_{old_stamp}_{counter}{suffix}")
        counter += 1
    output_path.rename(archived)
    if meta_path.exists():
        try:
            meta_path.unlink()
        except Exception:
            pass
    print(f"  (archivada la anterior como: {archived.name})")


def _meta_path(output_path: Path) -> Path:
    return META_DIR / (output_path.stem + ".meta.json")


def _write_meta(output_path: Path, company_slug: str) -> None:
    meta = {
        "company_slug": company_slug,
        "saved_at": datetime.now().strftime("%Y-%m-%d_%H%M"),
    }
    try:
        _meta_path(output_path).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def _read_meta(meta_path: Path) -> tuple[str, str]:
    if not meta_path.exists():
        return "", ""
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data.get("company_slug", ""), data.get("saved_at", "")
    except Exception:
        return "", ""


def _slugify(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text or "empresa"
