"""Genera el PDF final usando la API de Reactive Resume (rxresu.me).

El usuario arma UN resume "plantilla" en rxresu.me (con el template, layout,
colores y tipografía que quiera). En cada corrida, este módulo:

    1. POST /resumes/{id}/duplicate  -> clona esa plantilla
    2. GET  /resumes/{id}            -> trae la copia (con el estilo intacto)
    3. mergea los datos customizados por Claude sobre la copia
       (SOLO basics/summary/sections.items — nunca toca metadata/design/layout)
    4. PUT  /resumes/{id}            -> guarda
    5. GET  /resumes/{id}/pdf        -> descarga el PDF binario
    6. DELETE /resumes/{id}          -> limpia la copia

La plantilla se identifica por slug (visible en la URL del editor de rxresu.me
cuando editás el resume) — configurable vía BASE_RESUME_SLUG en .env.
"""
import json
import os
import re
import time
import uuid
from datetime import date, datetime
from pathlib import Path

import requests

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
META_DIR = OUTPUT_DIR / ".meta"
META_DIR.mkdir(exist_ok=True)

RR_BASE_URL = "https://rxresu.me/api/openapi"


def download_cv_pdf(cv_data: dict, job_info: dict) -> str:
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
    keep_copy = os.getenv("KEEP_GENERATED_RESUME", "").lower() in ("1", "true", "yes")

    company_slug = _slugify(job_info.get("company", "empresa"))
    title_slug = _slugify(job_info.get("title", "posicion"))[:30]
    today = date.today().isoformat()

    session = requests.Session()
    session.headers.update({"x-api-key": api_key})

    dup_id = _duplicate_resume(session, base_id, company_slug, title_slug, today)
    try:
        base = _get_resume(session, dup_id)
        merged = _merge_cv_into_resume(base["data"], cv_data)
        _update_resume(session, dup_id, merged)
        pdf_bytes = _download_pdf(session, dup_id)
    finally:
        if not keep_copy:
            _delete_resume(session, dup_id)

    filename = "Federico_Gewisgold-cv.pdf"
    output_path = OUTPUT_DIR / filename
    _archive_existing(output_path)
    output_path.write_bytes(pdf_bytes)
    _write_meta(output_path, company_slug, title_slug)

    print(f"  Guardado en: {output_path}")
    return str(output_path)


# ── HTTP helpers ────────────────────────────────────────────────────────────

def _duplicate_resume(session, base_id: str, company_slug: str, title_slug: str, today: str) -> str:
    unique = uuid.uuid4().hex[:8]
    slug = f"{company_slug}-{title_slug}-{today}-{unique}"[:60]
    name = "Federico Gewisgold - CV"
    payload = {"name": name, "slug": slug, "tags": ["job-automator"]}
    url = f"{RR_BASE_URL}/resumes/{base_id}/duplicate"

    for attempt in range(3):
        body = payload if attempt == 0 else {"name": name, "tags": ["job-automator"]}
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
    resp = _request_with_retry(session, "GET", f"{RR_BASE_URL}/resumes/{resume_id}")
    return resp.json()


def _update_resume(session, resume_id: str, data: dict) -> None:
    _request_with_retry(
        session, "PUT", f"{RR_BASE_URL}/resumes/{resume_id}",
        json={"data": data},
    )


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
# Solo pisamos basics/summary y los items[] de cada sección. Metadata (template,
# layout, colores, tipografía, márgenes) se mantiene tal como el usuario la
# configuró en la plantilla base.

def _merge_cv_into_resume(base: dict, cv: dict) -> dict:
    merged = dict(base)

    pi = cv.get("personalInfo", {})
    basics = dict(merged.get("basics", {}))
    basics.update({
        "name": pi.get("fullName", ""),
        "headline": pi.get("profession", ""),
        "email": pi.get("email", ""),
        "phone": pi.get("phone", ""),
        "location": pi.get("city", ""),
    })
    website_url = pi.get("website", "") or ""
    basics["website"] = {"url": website_url, "label": ""}
    merged["basics"] = basics

    summary = dict(merged.get("summary", {}))
    summary["content"] = _text_to_html(pi.get("summary", ""))
    merged["summary"] = summary

    sections = dict(merged.get("sections", {}))
    sections["experience"] = _set_items(sections.get("experience"), [
        {
            "id": exp.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "company": exp.get("company", ""),
            "position": exp.get("jobTitle", ""),
            "location": "",
            "period": _period(exp.get("startDate"), exp.get("endDate"), exp.get("current")),
            "website": {"url": "", "label": "", "inlineLink": False},
            "summary": _text_to_html(exp.get("description", "")),
            "description": _text_to_html(exp.get("description", "")),
            "roles": [],
        }
        for exp in cv.get("experience", [])
    ])
    sections["education"] = _set_items(sections.get("education"), [
        {
            "id": edu.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "school": edu.get("institution", ""),
            "degree": edu.get("degree", ""),
            "area": "",
            "grade": "",
            "location": "",
            "period": _period(edu.get("startDate"), edu.get("endDate"), edu.get("current")),
            "website": {"url": "", "label": "", "inlineLink": False},
            "summary": _text_to_html(edu.get("description", "")),
            "description": _text_to_html(edu.get("description", "")),
        }
        for edu in cv.get("education", [])
    ])
    sections["projects"] = _set_items(sections.get("projects"), [
        {
            "id": proj.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "name": proj.get("name", ""),
            "period": "",
            "website": {"url": proj.get("link", "") or "", "label": "", "inlineLink": False},
            "summary": _text_to_html(proj.get("description", "")),
            "description": _text_to_html(proj.get("description", "")),
            "keywords": [],
        }
        for proj in cv.get("projects", [])
    ])
    sections["skills"] = _set_items(sections.get("skills"), [
        _skill_item(entry)
        for entry in cv.get("skills", [])
    ])
    sections["languages"] = _set_items(sections.get("languages"), [
        {
            "id": lang.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "language": lang.get("language", ""),
            "fluency": lang.get("level", ""),
            "level": 0,
            "description": "",
        }
        for lang in cv.get("languages", [])
    ])
    sections["certifications"] = _set_items(sections.get("certifications"), [
        {
            "id": cert.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "title": cert.get("name", ""),
            "issuer": cert.get("issuer", ""),
            "date": cert.get("date", ""),
            "website": {"url": cert.get("link", "") or "", "label": "", "inlineLink": False},
            "summary": _text_to_html(cert.get("description", "")),
            "description": _text_to_html(cert.get("description", "")),
        }
        for cert in cv.get("certifications", [])
    ])
    sections["references"] = _set_items(sections.get("references"), [
        {
            "id": ref.get("id") or uuid.uuid4().hex,
            "visible": True,
            "hidden": False,
            "name": ref.get("name", ""),
            "position": ref.get("position", ""),
            "phone": ref.get("phone", ""),
            "website": {"url": "", "label": "", "inlineLink": False},
            "summary": _text_to_html(ref.get("description", "")),
            "description": _text_to_html(ref.get("description", "")),
        }
        for ref in cv.get("references", [])
    ])
    linkedin = (pi.get("linkedin") or "").strip()
    if linkedin:
        linkedin_url = linkedin if linkedin.startswith("http") else f"https://linkedin.com/in/{linkedin}"
    else:
        linkedin_url = ""
    github = (pi.get("github") or "").strip()
    if github:
        github_url = github if github.startswith("http") else f"https://github.com/{github}"
    else:
        github_url = ""
    contact_parts = []
    if linkedin_url:
        contact_parts.append(linkedin_url.replace("https://", ""))
    if github_url:
        contact_parts.append(github_url.replace("https://", ""))
    if contact_parts:
        basics["website"] = {"url": linkedin_url or github_url, "label": " | ".join(contact_parts)}
    sections["profiles"] = _set_items(sections.get("profiles"), [])

    merged["sections"] = sections
    return merged


def _profile_item(network: str, icon: str, username_raw: str, url: str) -> dict:
    username = username_raw.rstrip("/").split("/")[-1]
    return {
        "id": uuid.uuid4().hex,
        "visible": True,
        "hidden": False,
        "network": network,
        "username": username,
        "icon": icon,
        "iconColor": "",
        "url": {"url": url, "label": "", "inlineLink": False},
        "website": {"url": url, "label": "", "inlineLink": False},
    }


def _skill_item(entry) -> dict:
    """Acepta:
      - dict {category, items[]}  -> categoría con keywords (formato del CV)
      - str "Python"              -> skill individual (retro-compat)
    """
    if isinstance(entry, dict):
        name = entry.get("category") or entry.get("name") or ""
        keywords = entry.get("items") or entry.get("keywords") or []
    else:
        name, keywords = str(entry), []
    return {
        "id": uuid.uuid4().hex,
        "visible": True,
        "hidden": False,
        "name": name,
        "icon": "",
        "iconColor": "",
        "proficiency": "",
        "level": 0,
        "keywords": list(keywords),
        "description": "",
    }


def _set_items(base_section: dict | None, items: list) -> dict:
    """Reemplaza items[] preservando el resto de la config de la sección
    (title, columns, keepTogether, etc. — la personalización del usuario)."""
    section = dict(base_section or {})
    section["items"] = items
    return section


# ── Archivado de PDFs anteriores ────────────────────────────────────────────

def _archive_existing(output_path: Path) -> None:
    """Si ya existe un PDF con el nombre limpio, lo renombra con la empresa
    del PDF viejo (leída del sidecar .meta.json) + su timestamp de creación,
    para dejar libre el nombre principal. Así 'Federico_Gewisgold-cv.pdf'
    siempre es el CV más reciente, y los archivados conservan la empresa
    correcta para la que fueron generados."""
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
    stem = output_path.stem  # "Federico_Gewisgold-cv"
    archived = output_path.with_name(f"{stem}_{old_company}_{old_stamp}.pdf")
    counter = 2
    while archived.exists():
        archived = output_path.with_name(f"{stem}_{old_company}_{old_stamp}_{counter}.pdf")
        counter += 1
    output_path.rename(archived)
    if meta_path.exists():
        try:
            meta_path.unlink()
        except Exception:
            pass
    print(f"  (archivado el anterior como: {archived.name})")


def _meta_path(output_path: Path) -> Path:
    return META_DIR / (output_path.stem + ".meta.json")


def _write_meta(output_path: Path, company_slug: str, title_slug: str) -> None:
    meta = {
        "company_slug": company_slug,
        "title_slug": title_slug,
        "saved_at": datetime.now().strftime("%Y-%m-%d_%H%M"),
    }
    try:
        _meta_path(output_path).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass  # best-effort: si falla, el archivado usará mtime + "anterior"


def _read_meta(meta_path: Path) -> tuple[str, str]:
    if not meta_path.exists():
        return "", ""
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data.get("company_slug", ""), data.get("saved_at", "")
    except Exception:
        return "", ""


# ── Utilidades ──────────────────────────────────────────────────────────────

def _period(start: str | None, end: str | None, current: bool | None) -> str:
    if not start and not end:
        return ""
    if current:
        return f"{start or ''} – Present"
    if not end:
        return start or ""
    return f"{start or ''} – {end}"


def _text_to_html(text: str) -> str:
    if not text:
        return ""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    bullets = [ln for ln in lines if ln.startswith("•")]
    if bullets and len(bullets) == len(lines):
        items = "".join(f"<li>{_esc(ln.lstrip('•').strip())}</li>" for ln in lines)
        return f"<ul>{items}</ul>"
    return "<p>" + "<br>".join(_esc(ln) for ln in lines) + "</p>"


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;"))


def _slugify(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text or "cv"
