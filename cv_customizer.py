import json
import re
from pathlib import Path
from anthropic import Anthropic

client = Anthropic()

CV_BASE = json.loads(Path("cv_base.json").read_text(encoding="utf-8"))

SCHEMA = """{
  "personalInfo": {
    "fullName": "string",
    "profession": "string  (adaptar título al rol de la oferta)",
    "email": "string  (no cambiar)",
    "phone": "string  (no cambiar)",
    "city": "string  (no cambiar)",
    "linkedin": "string  (no cambiar)",
    "website": "string",
    "summary": "string  (3-4 oraciones, específico para esta oferta, con keywords de la descripción)"
  },
  "experience": [
    {
      "id": "string",
      "jobTitle": "string  (no cambiar)",
      "company": "string  (no cambiar)",
      "startDate": "YYYY-MM",
      "endDate": "YYYY-MM o string vacío si sigue en el rol",
      "current": "boolean",
      "description": "string  (bullets con •, separados por \\n, reordenados por relevancia a la oferta)"
    }
  ],
  "education": [
    {
      "id": "string",
      "degree": "string",
      "institution": "string",
      "startDate": "YYYY-MM",
      "endDate": "YYYY-MM",
      "current": "boolean",
      "description": "string"
    }
  ],
  "projects": [
    {
      "id": "string",
      "name": "string",
      "description": "string  (máximo 2 proyectos, los más relevantes para la oferta)",
      "link": "string"
    }
  ],
  "skills": ["string  (array flat, reordenado por relevancia a la oferta)"],
  "languages": [
    { "id": "string", "language": "string", "level": "string" }
  ],
  "certifications": [],
  "references": []
}"""


def customize_cv(job_info: dict) -> dict:
    cv_json = json.dumps(CV_BASE, ensure_ascii=False, indent=2)

    prompt = f"""Sos un experto en redacción de CVs y optimización ATS para el mercado tech.

Tu tarea es customizar el CV base para adaptarlo a esta oferta laboral específica.

REGLAS CRÍTICAS (no negociables):
- NUNCA inventes experiencia, habilidades, tecnologías ni logros que no estén en el CV base
- Solo adapta el énfasis, el orden y el lenguaje de lo que ya existe
- No cambies fechas, nombres de empresas ni el nombre del candidato
- Usa keywords de la oferta de forma natural (no forzada) en el summary y bullets
- El título (profession) puede adaptarse al lenguaje de la oferta (ej: si la oferta dice "Data Engineer", podés ajustarlo si es coherente con la experiencia real)
- Máximo 2 proyectos: elegí los más relevantes para esta oferta
- Reordená los bullets de cada experiencia poniendo los más relevantes primero
- El summary debe ser concreto y específico para esta oferta, no genérico
- Respondé ÚNICAMENTE con el JSON, sin explicaciones ni markdown

CV BASE:
{cv_json}

OFERTA LABORAL:
Título: {job_info.get("title", "")}
Empresa: {job_info.get("company", "")}
URL: {job_info.get("url", "")}

Descripción:
{job_info.get("description", "")[:4000]}

ESQUEMA DEL JSON A DEVOLVER:
{SCHEMA}"""

    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()

    # Strip markdown code fences if present
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Retry once with explicit instruction
        response2 = client.messages.create(
            model="claude-sonnet-5",
            max_tokens=4096,
            messages=[
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": "El JSON tiene errores de formato. Devolvé únicamente el JSON corregido, sin texto adicional.",
                },
            ],
        )
        raw2 = response2.content[0].text.strip()
        raw2 = re.sub(r"^```(?:json)?\s*", "", raw2)
        raw2 = re.sub(r"\s*```$", "", raw2)
        return json.loads(raw2)
