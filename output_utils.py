"""Helpers compartidos para guardar archivos en output/ sin pisar los anteriores.

El archivo "limpio" (p.ej. Federico_Gewisgold-cv.pdf) siempre es el más reciente.
Antes de escribir uno nuevo, el anterior se renombra a
<stem>_<empresa>_<timestamp><ext>, leyendo la empresa de un sidecar .meta.json
en output/.meta/.
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

OUTPUT_DIR = Path("output")
META_DIR = OUTPUT_DIR / ".meta"


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    META_DIR.mkdir(exist_ok=True)


def slugify(text: str, default: str = "cv") -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text or default


def archive_existing(output_path: Path) -> None:
    """Si ya existe `output_path`, lo renombra con la empresa (del sidecar) y
    el timestamp de cuando se generó, para dejar libre el nombre principal."""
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
    old_company = old_company or "anterior"

    stem, suffix = output_path.stem, output_path.suffix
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
    print(f"  (archivado el anterior como: {archived.name})")


def write_meta(output_path: Path, company_slug: str, **extra) -> None:
    meta = {
        "company_slug": company_slug,
        "saved_at": datetime.now().strftime("%Y-%m-%d_%H%M"),
        **extra,
    }
    try:
        ensure_dirs()
        _meta_path(output_path).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass  # best-effort: si falla, el archivado usa mtime + "anterior"


def _meta_path(output_path: Path) -> Path:
    return META_DIR / (output_path.stem + ".meta.json")


def _read_meta(meta_path: Path) -> tuple[str, str]:
    if not meta_path.exists():
        return "", ""
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data.get("company_slug", ""), data.get("saved_at", "")
    except Exception:
        return "", ""
