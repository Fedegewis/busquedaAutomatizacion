"""Genera el PDF final usando la API de Reactive Resume (rxresu.me).

El usuario arma UN resume "plantilla" en rxresu.me (template, colores,
tipografía). En cada corrida, este módulo:

    1. POST /resumes/{id}/duplicate  -> clona esa plantilla
    2. GET  /resumes/{id}            -> trae la copia (con el estilo intacto)
    3. mergea los datos customizados por Claude sobre la copia y ajusta, SOLO
       en la copia: idioma (locale), títulos de sección y orden de secciones
       (Experiencia antes que Educación), para que un ATS los lea bien
    4. PUT  /resumes/{id}            -> guarda
    5. GET  /resumes/{id}/pdf        -> descarga el PDF binario
    6. DELETE /resumes/{id}          -> limpia la copia

La plantilla se identifica por BASE_RESUME_ID en .env (UUID visible en la URL
del editor: rxresu.me/builder/<ID>). La plantilla original nunca se modifica.
"""
import os
import time
import uuid
from datetime import date

import requests

from output_utils import OUTPUT_DIR, archive_existing, ensure_dirs, slugify, write_meta

RR_BASE_URL = "https://rxresu.me/api/openapi"

PDF_FILENAME = "Federico_Gewisgold-cv.pdf"

# Títulos estándar que los ATS reconocen, por idioma del CV.
SECTION_TITLES = {
    "English": {
        "summary": "Summary",
        "experience": "Experience",
        "projects": "Projects",
        "education": "Education",
        "skills": "Skills",
        "languages": "Languages",
        "certifications": "Certifications",
        "references": "References",
    },
    "Spanish": {
        "summary": "Perfil profesional",
        "experience": "Experiencia",
        "projects": "Proyectos",
        "education": "Educación",
        "skills": "Habilidades",
        "languages": "Idiomas",
        "certifications": "Certificaciones",
        "references": "Referencias",
    },
}
LOCALES = {"English": "en-US", "Spanish": "es-ES"}

# Orden deseado dentro de cada columna de la plantilla. Lo que no aparece acá
# queda después, en el orden que ya tenía.
SECTION_ORDER = ["profiles", "summary", "experience", "projects", "education",
                 "skills", "certifications", "languages"]

MONTHS = {
    "English": ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "Spanish": ["ene.", "feb.", "mar.", "abr.", "may.", "jun.",
                "jul.", "ago.", "sep.", "oct.", "nov.", "dic."],
}
PRESENT = {"English": "Present", "Spanish": "Actualidad"}


def download_cv_pdf(cv_data: dict, job_info: dict, language: str = "Spanish") -> str:
    api_key = os.getenv("REACTIVE_RESUME_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Falta REACTIVE_RESUME_API_KEY en .env — generala en "
            "rxresu.me → Settings → API Keys"
        )
    base_id = os.getenv("BASE_RESUME_ID")
    if not base_id:
        raise RuntimeError(
            "Falta BASE_RESUME_ID en .env — armá un resume 'plantilla' en "
            "rxresu.me con el diseño que quieras, y pegá su ID (el UUID que "
            "aparece en la URL del editor: rxresu.me/builder/<ID>)."
        )
    if language not in SECTION_TITLES:
        language = "Spanish"
    keep_copy = os.getenv("KEEP_GENERATED_RESUME", "").lower() in ("1", "true", "yes")

    company_slug = slugify(job_info.get("company", ""), "empresa")
    title_slug = slugify(job_info.get("title", ""), "posicion")[:30]

    session = requests.Session()
    session.headers.update({"x-api-key": api_key})

    dup_id = _duplicate_resume(session, base_id, company_slug, title_slug)
    try:
        base = _get_resume(session, dup_id)
        merged = _merge_cv_into_resume(base["data"], cv_data, language)
        _update_resume(session, dup_id, merged)
        pdf_bytes = _download_pdf(session, dup_id)
    finally:
        if not keep_copy:
            _delete_resume(session, dup_id)

    ensure_dirs()
    output_path = OUTPUT_DIR / PDF_FILENAME
    archive_existing(output_path)
    output_path.write_bytes(pdf_bytes)
    write_meta(output_path, company_slug, title_slug=title_slug, language=language)

    print(f"  Guardado en: {output_path}")
    return str(output_path)


# ── HTTP helpers ────────────────────────────────────────────────────────────

def _duplicate_resume(session, base_id: str, company_slug: str, title_slug: str) -> str:
    unique = uuid.uuid4().hex[:8]
    slug = f"{company_slug}-{title_slug}-{date.today().isoformat()}-{unique}"[:60]
    name = "Federico Gewisgold - CV"
    url = f"{RR_BASE_URL}/resumes/{base_id}/duplicate"

    last_err = None
    for attempt in range(3):
        body = {"name": name, "tags": ["job-automator"]}
        if attempt == 0:
            body["slug"] = slug
        resp = session.post(url, json=body, timeout=30)
        if resp.ok:
            break
        last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
        if resp.status_code < 500 and attempt > 0:
            raise RuntimeError(f"Error al duplicar resume: {last_err}")
        time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError(f"Error al duplicar resume tras 3 intentos: {last_err}")

    dup_id = resp.json()
    if not isinstance(dup_id, str):
        raise RuntimeError(f"Respuesta inesperada al duplicar resume: {dup_id!r}")
    return dup_id


def _get_resume(session, resume_id: str) -> dict:
    return _request_with_retry(session, "GET", f"{RR_BASE_URL}/resumes/{resume_id}").json()


def _update_resume(session, resume_id: str, data: dict) -> None:
    _request_with_retry(session, "PUT", f"{RR_BASE_URL}/resumes/{resume_id}", json={"data": data})


def _request_with_retry(session, method: str, url: str, retries: int = 3, **kwargs) -> requests.Response:
    kwargs.setdefault("timeout", 30)
    last_err = None
    for attempt in range(retries):
        resp = session.request(method, url, **kwargs)
        if resp.ok:
            return resp
        last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
        if resp.status_code < 500 and attempt > 0:
            break
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{method} {url.split('/resumes/')[-1]} falló: {last_err}")


def _download_pdf(session, resume_id: str) -> bytes:
    url = f"{RR_BASE_URL}/resumes/{resume_id}/pdf"
    last_err = None
    for attempt in range(5):
        resp = session.get(url, params={"target": "resume"}, timeout=60)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("application/pdf"):
            return resp.content
        last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"No se pudo descargar el PDF: {last_err}")


def _delete_resume(session, resume_id: str) -> None:
    try:
        session.delete(f"{RR_BASE_URL}/resumes/{resume_id}", timeout=30)
    except Exception:
        pass  # limpieza best-effort


# ── Mapeo cv_base.json  →  Reactive Resume ResumeData ───────────────────────
# Se pisan basics, summary y los items[] de cada sección. Del diseño solo se
# tocan locale, títulos de sección y orden de secciones; template, colores,
# tipografía y márgenes quedan como el usuario los configuró.

def _merge_cv_into_resume(base: dict, cv: dict, language: str) -> dict:
    merged = dict(base)
    titles = SECTION_TITLES[language]
    pi = cv.get("personalInfo", {})

    basics = dict(merged.get("basics", {}))
    basics.update({
        "name": pi.get("fullName", ""),
        "headline": pi.get("profession", ""),
        "email": pi.get("email", ""),
        "phone": pi.get("phone", ""),
        "location": pi.get("city", ""),
    })
    basics["website"] = _contact_line(pi)
    merged["basics"] = basics

    summary = dict(merged.get("summary", {}))
    summary["content"] = _text_to_html(pi.get("summary", ""))
    summary["title"] = titles["summary"]
    merged["summary"] = summary

    def dates(item):
        return _dates(item.get("startDate"), item.get("endDate"), item.get("current"))

    def period(item):
        return _period(item.get("startDate"), item.get("endDate"), item.get("current"), language)

    sections = dict(merged.get("sections", {}))
    sections["experience"] = _set_items(sections.get("experience"), titles["experience"], [
        {
            "id": _new_id(),
            "hidden": False,
            "company": exp.get("company", ""),
            "position": exp.get("jobTitle", ""),
            "location": exp.get("location", ""),
            "period": period(exp),
            "dates": dates(exp),
            "website": _link(""),
            "description": _text_to_html(exp.get("description", "")),
            "roles": [],
        }
        for exp in cv.get("experience", [])
    ])
    sections["education"] = _set_items(sections.get("education"), titles["education"], [
        {
            "id": _new_id(),
            "hidden": False,
            "school": edu.get("institution", ""),
            "degree": edu.get("degree", ""),
            "area": "",
            "grade": "",
            "location": edu.get("location", ""),
            "period": period(edu),
            "dates": dates(edu),
            "website": _link(""),
            "description": _text_to_html(edu.get("description", "")),
        }
        for edu in cv.get("education", [])
    ])
    sections["projects"] = _set_items(sections.get("projects"), titles["projects"], [
        {
            "id": _new_id(),
            "hidden": False,
            "name": proj.get("name", ""),
            "period": period(proj),
            "dates": dates(proj),
            "website": _link(proj.get("link", "")),
            "description": _text_to_html(proj.get("description", "")),
        }
        for proj in cv.get("projects", [])
    ])
    sections["skills"] = _set_items(sections.get("skills"), titles["skills"], [
        _skill_item(entry) for entry in cv.get("skills", [])
    ])
    sections["languages"] = _set_items(sections.get("languages"), titles["languages"], [
        {
            "id": _new_id(),
            "hidden": False,
            "language": lang.get("language", ""),
            "fluency": lang.get("level", ""),
            "level": 0,
        }
        for lang in cv.get("languages", [])
    ])
    sections["certifications"] = _set_items(sections.get("certifications"), titles["certifications"], [
        {
            "id": _new_id(),
            "hidden": False,
            "title": cert.get("name", ""),
            "issuer": cert.get("issuer", ""),
            "date": cert.get("date", ""),
            "website": _link(cert.get("link", "")),
            "description": _text_to_html(cert.get("description", "")),
        }
        for cert in cv.get("certifications", [])
    ])
    sections["references"] = _set_items(sections.get("references"), titles["references"], [
        {
            "id": _new_id(),
            "hidden": False,
            "name": ref.get("name", ""),
            "position": ref.get("position", ""),
            "phone": ref.get("phone", ""),
            "website": _link(""),
            "description": _text_to_html(ref.get("description", "")),
        }
        for ref in cv.get("references", [])
    ])
    # LinkedIn/GitHub/portfolio van como texto plano en la línea de contacto
    # (ver _contact_line): así el ATS ve las URLs completas. La sección de
    # perfiles con íconos solo mostraría el username.
    sections["profiles"] = _set_items(sections.get("profiles"), None, [])
    merged["sections"] = sections

    merged["metadata"] = _adjust_metadata(merged.get("metadata", {}), language)
    return merged


def _adjust_metadata(metadata: dict, language: str) -> dict:
    metadata = dict(metadata)
    page = dict(metadata.get("page", {}))
    page["locale"] = LOCALES[language]
    metadata["page"] = page

    layout = dict(metadata.get("layout", {}))
    pages = []
    for pg in layout.get("pages", []):
        pg = dict(pg)
        for column in ("main", "sidebar"):
            if isinstance(pg.get(column), list):
                pg[column] = _reorder(pg[column])
        pages.append(pg)
    if pages:
        layout["pages"] = pages
    metadata["layout"] = layout
    return metadata


def _reorder(column: list) -> list:
    rank = {name: i for i, name in enumerate(SECTION_ORDER)}
    known = sorted((s for s in column if s in rank), key=lambda s: rank[s])
    return known + [s for s in column if s not in rank]


def _contact_line(pi: dict) -> dict:
    """Una sola línea 'linkedin.com/in/... | github.com/... | sitio' con las
    URLs completas como texto (lo que lee el ATS). El link clickeable apunta a
    LinkedIn, que es lo primero que abre un reclutador."""
    urls = []
    linkedin = (pi.get("linkedin") or "").strip()
    if linkedin:
        urls.append(linkedin if linkedin.startswith("http") else f"https://linkedin.com/in/{linkedin}")
    github = (pi.get("github") or "").strip()
    if github:
        urls.append(github if github.startswith("http") else f"https://github.com/{github}")
    website = (pi.get("website") or "").strip()
    if website:
        urls.append(website if website.startswith("http") else f"https://{website}")
    if not urls:
        return {"url": "", "label": ""}
    label = " | ".join(u.replace("https://", "").replace("http://", "").rstrip("/") for u in urls)
    return {"url": urls[0], "label": label}


def _skill_item(entry) -> dict:
    """Acepta dict {category, items[]} (formato del CV) o un str suelto."""
    if isinstance(entry, dict):
        name = entry.get("category") or entry.get("name") or ""
        keywords = entry.get("items") or entry.get("keywords") or []
    else:
        name, keywords = str(entry), []
    return {
        "id": _new_id(),
        "hidden": False,
        "icon": "",
        "iconColor": "",
        "name": name,
        "proficiency": "",
        "level": 0,
        "keywords": list(keywords),
    }


def _set_items(base_section: dict | None, title: str | None, items: list) -> dict:
    """Reemplaza items[] (y el título, si se pasa) preservando el resto de la
    config de la sección (columns, keepTogether, etc.)."""
    section = dict(base_section or {})
    section["items"] = items
    if title is not None:
        section["title"] = title
    return section


def _link(url: str) -> dict:
    return {"url": url or "", "label": "", "inlineLink": False}


def _new_id() -> str:
    return str(uuid.uuid4())


# ── Fechas ──────────────────────────────────────────────────────────────────

def _dates(start: str | None, end: str | None, current: bool | None) -> dict:
    return {"start": start or None, "end": None if current else (end or None), "present": bool(current)}


def _period(start: str | None, end: str | None, current: bool | None, language: str) -> str:
    """'Oct 2024 – Present' / 'oct. 2024 – Actualidad'. Mismo formato en
    todo el CV para que el ATS calcule bien los años de experiencia."""
    if not start and not end:
        return ""
    first = _fmt_month(start, language)
    if current:
        return f"{first} – {PRESENT[language]}"
    if not end:
        return first
    return f"{first} – {_fmt_month(end, language)}" if first else _fmt_month(end, language)


def _fmt_month(value: str | None, language: str) -> str:
    if not value:
        return ""
    try:
        year, month = value.split("-")[:2]
        return f"{MONTHS[language][int(month) - 1]} {year}"
    except (ValueError, IndexError):
        return value


# ── HTML ────────────────────────────────────────────────────────────────────

def _text_to_html(text: str) -> str:
    if not text:
        return ""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if all(ln.startswith("•") for ln in lines):
        items = "".join(f"<li>{_esc(ln.lstrip('•').strip())}</li>" for ln in lines)
        return f"<ul>{items}</ul>"
    return "<p>" + "<br>".join(_esc(ln) for ln in lines) + "</p>"


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
