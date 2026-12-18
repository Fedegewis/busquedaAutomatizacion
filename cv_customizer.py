import json
import re
from pathlib import Path

import llm
from ats_report import contains, contains_quote, forms

BASE_DIR = Path(__file__).resolve().parent
CV_BASE = json.loads((BASE_DIR / "cv_base.json").read_text(encoding="utf-8"))

# Tope de caracteres de la oferta que se le manda a Claude. Alto a propósito:
# los requisitos ("Requirements", "Must have") suelen estar al final del texto.
MAX_JD_CHARS = 12000

SCHEMA = """{
  "personalInfo": {
    "fullName": "string  (do not change)",
    "profession": "string  (EXACTLY one of headlineOptions from the base CV, copied verbatim)",
    "email": "string  (do not change)",
    "phone": "string  (do not change)",
    "city": "string  (do not change)",
    "linkedin": "string  (do not change)",
    "github": "string  (do not change)",
    "website": "string  (do not change)",
    "summary": "string  (3-4 sentences, specific to this offer, with keywords from description. In the OUTPUT LANGUAGE)"
  },
  "experience": [
    {
      "id": "string",
      "jobTitle": "string  (do not change)",
      "company": "string  (do not change)",
      "startDate": "YYYY-MM",
      "endDate": "YYYY-MM or empty string if current",
      "current": "boolean",
      "description": "string  (bullets with •, separated by \\n, reordered by relevance. In the OUTPUT LANGUAGE)"
    }
  ],
  "projects": [
    {
      "id": "string",
      "name": "string",
      "description": "string  (most relevant to the offer first. In the OUTPUT LANGUAGE)",
      "link": "string  (do not change)"
    }
  ],
  "skills": [
    { "category": "string  (translate to OUTPUT LANGUAGE; do not change structure)",
      "items":    ["string  (reorder by relevance to offer; do not invent technologies)"] }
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
  "languages": [
    { "id": "string", "language": "string", "level": "string" }
  ],
  "certifications": [],
  "references": [],
  "_ats": {
    "jdKeywords": [
      {
        "term": "string  (copied EXACTLY as written in the job description)",
        "aliases": ["string  (other names for the SAME thing: acronym, full name, translation, spelling)"],
        "evidence": "string  (short VERBATIM quote from the base CV that proves it, or empty string)"
      }
    ]
  }
}"""


def _detect_english(title: str, description: str) -> bool:
    sample = f"{title} {description[:1500]}".lower()
    en_markers = ["requirements", "experience", "responsibilities", "about us",
                  "we are looking", "you will", "what you", "the role",
                  "qualifications", "skills", "team", "work with",
                  "apply", "job description", "about the role", "must have",
                  "nice to have", "preferred", "required"]
    es_markers = ["requisitos", "experiencia en", "responsabilidades",
                  "sobre nosotros", "buscamos", "el puesto", "el rol",
                  "habilidades", "conocimientos", "incorporarse",
                  "descripción del puesto", "funciones", "tareas",
                  "jornada", "contrato", "vacante", "postularse"]
    en_count = sum(1 for m in en_markers if m in sample)
    es_count = sum(1 for m in es_markers if m in sample)
    return en_count > es_count


def resolve_language(job_info: dict) -> str:
    """'English' o 'Spanish': el elegido por el usuario o el detectado."""
    override = job_info.get("lang_override")
    if override:
        return override
    detected = _detect_english(job_info.get("title", ""), job_info.get("description", ""))
    return "English" if detected else "Spanish"


def headline_options() -> list[str]:
    pi = CV_BASE.get("personalInfo", {})
    options = [o for o in pi.get("headlineOptions", []) if o]
    base = pi.get("profession", "")
    if base and base not in options:
        options.insert(0, base)
    return options


def customize_cv(job_info: dict) -> tuple[dict, list[dict]]:
    """Devuelve (cv_customizado, keywords_de_la_oferta). Cada keyword es
    {term, aliases, evidence}; evidence vacío = no está en el CV base."""
    cv_json = json.dumps(CV_BASE, ensure_ascii=False, indent=2)
    output_lang = resolve_language(job_info)
    is_english = output_lang == "English"
    print(f"  Idioma del CV: {output_lang}")

    description = job_info.get("description", "")
    if len(description) > MAX_JD_CHARS:
        print(f"  [aviso] La oferta tiene {len(description)} caracteres; se usan los primeros {MAX_JD_CHARS}.")
        description = description[:MAX_JD_CHARS]

    options = "\n".join(f"  - {o}" for o in headline_options())

    prompt = f"""You are a senior CV writer specialized in tech and ATS optimization. Customize the base CV to maximize match with the job offer without inventing anything.

OUTPUT LANGUAGE: {output_lang}. ALL visible text in the CV (summary, bullets, project descriptions, degree names, skill category names) MUST be written in {output_lang}. This is non-negotiable.

INVIOLABLE RULES:
1. DO NOT INVENT technologies, experience, companies, titles, projects, achievements. If the offer asks for something not in the CV, DO NOT mention it.
2. DO NOT alter dates, company names, real job titles, contact data (email/phone/city/linkedin/github/website), or project links.
3. PRESERVE METRICS from the CV verbatim ("40-60%", "3 APIs"). Do not round or rephrase.
4. DO NOT remove experiences, education, or skill categories. DO NOT reorder experience[] entries — keep them in the exact same order as the base CV (reverse chronological). You may reorder bullets WITHIN each experience.
5. DO NOT inflate seniority: assertive/technical register OK; "Senior/Lead/Staff/Architect" only if real.
6. Return ONLY valid JSON, no markdown, no extra text.

LANGUAGE RULES for {output_lang} output:
  - Translate to {output_lang}: summary, experience[].description, projects[].description, education[].degree and education[].description, skills[].category (e.g. "Lenguajes" → "Programming Languages", "Bases de Datos" → "Databases", "Frameworks & Herramientas" → "Frameworks & Tools").
  - DO NOT translate: proper nouns (companies, technologies, institutions, project names), contact data.
  - languages[]: if {output_lang} is English, translate language names and levels (e.g. "Inglés" → "English", "Intermedio (B1/B2)" → "Intermediate (B1/B2)", "Básico" → "Basic", "Nativo" → "Native"). If Spanish, keep as-is.

PHASE 1 — GAP ANALYSIS (mental, do not output):
1. Read the WHOLE job description, including requirements at the end. Extract the most critical hard skills/technologies/responsibilities.
2. For each: [MATCH] if literal in CV | [ADJACENT] if there's a genuine analogue (e.g. JD asks Golang and CV has concurrent Java) | [GAP] if nothing equivalent.
3. [MATCH]→emphasize, using the JD's exact wording. [ADJACENT]→reframe real experience as adjacent capability ("solid foundation in X applicable to Y"); FORBIDDEN: "experience in Y", "proficiency in Y", "worked with Y". [GAP]→silence.
4. Build "_ats.jdKeywords" (measures coverage, never shown in the CV): 15-25 entries, most important first. Cover the whole JD: languages, frameworks, tools, platforms, methodologies, practices, role terms. Include GAPs too.
   - One concept per entry: split lists ("iOS/Android" → two entries). Never list the same concept twice (e.g. its Spanish and English names): use aliases. Skip soft skills, benefits and company names.
   - aliases: strictly the same thing ("Inteligencia Artificial" → "IA", "AI"; "pruebas automatizadas" → "automated tests"). Never broader, narrower or merely related terms ("automatización" is NOT an alias of "Test Automation").
   - evidence: the quote must prove by itself that the candidate used or did exactly that. Related work is not evidence: collaborating with a QA team does not prove test automation, Git does not prove GitHub Actions, JavaScript does not prove TypeScript. Otherwise use "".
5. Every keyword with evidence MUST appear in the final CV, at least once, spelled as in the JD (summary, the relevant bullet, or skills).

PHASE 2 — SECTION EDITING:

profession (the headline under the name): choose EXACTLY ONE of these options, copied verbatim, the one closest to the job title and stack of the offer. Never write anything else here:
{options}

summary (3-4 sentences, ~350-500 chars): start with role + real years. Include 3-5 MATCH keywords using the JD's exact wording (ADJACENT only with framing). Close with concrete value to team/product. MUST be in {output_lang}.

experience[].description — bullet formula: [Strong verb] + [Tech/Tool] + [Context/Scale] + [Result/Metric if real]
  {"Verbs (English): Designed, Implemented, Built, Developed, Optimized, Automated, Integrated, Migrated, Delivered, Reduced. Never start with Helped/Assisted/Participated/Supported/Engaged." if is_english else "Verbs (Spanish): Diseñé, Implementé, Construí, Desarrollé, Optimicé, Automaticé, Integré, Migré, Entregué, Reduje. Nunca empezar con Ayudé/Asistí/Participé/Apoyé."}
  If the base bullet describes shared work ("Participé", "Colaboré"), keep the shared scope honest with {"'Contributed to', 'Partnered with', 'Worked with X to'" if is_english else "'Contribuí a', 'Trabajé junto a X para'"} — never turn shared work into sole ownership.
  METRICS: copy real ones VERBATIM; never invent, estimate or leave placeholders like "[X%]" or "[TBD]".
  KEYWORD INJECTION (hard rule): you may ONLY (a) replace a base CV term with the JD's synonym when they refer to the same thing (e.g. "APIs externas" → "REST APIs" if the JD says REST and they were REST); (b) when the JD uses the full name and the CV the acronym (or vice versa) for a technology or concept that IS in the CV, write both once, e.g. "Amazon Web Services (AWS)", "Inteligencia Artificial (IA)", "CI/CD (Continuous Integration/Continuous Delivery)"; (c) reorder bullets, most relevant first; (d) use stronger verbs. FORBIDDEN to add technical nouns, tools, patterns or concepts not already in the base CV (e.g. retries, circuit breakers, observability, event-driven, RAG, agents, microservices, Kubernetes) even if the JD mentions them. When in doubt: don't add it.
  Same number of bullets per experience. Format "• " + "\\n".

projects[]: reorder by relevance; apply the same bullet/keyword rules to descriptions; keep name and link unchanged. Only exclude a project if CLEARLY irrelevant.

skills[]: {"translate category names to English" if is_english else "keep category names in Spanish"}. DO NOT add new categories or items. Within each category, put MATCH and ADJACENT items first, using the JD's spelling when it is the same technology (e.g. "Node.js" vs "NodeJS").

education[]: degree and description {"translated to English (e.g. 'Ingeniería en Informática' → 'Computer Engineering')" if is_english else "stay in Spanish"}; institution is NEVER translated. Preserve "Graduación esperada"/"Expected graduation" phrasing if present.

PHASE 3 — TONE AND LENGTH:
Assertive, technical, specific. {"Simple past tense ('Designed')." if is_english else "Pretérito perfecto simple ('Diseñé')."}
BANNED generic/AI-sounding phrases (in any language): "results-driven", "proven track record", "demonstrated ability", "passionate", "proactive", "team player", "dynamic", "detail-oriented", "self-starter", "leverage/leveraging", "synergy", "cutting-edge", "seamless", "ability to work autonomously", "orientado a resultados", "apasionado", "proactivo". Use concrete facts instead.
Do not use em dashes (—) in the CV text; use commas or periods. Write numbers as "3+ APIs" / "4+ years", never "+3".
Target: summary 350-500 chars; bullets up to 180 chars each, and NEVER padded: if the base bullet is short, keep it short. Do not append context, beneficiaries, teams or outcomes that the base bullet does not state; projects 2-3 sentences.
The summary says "4+ años" / "4+ years": preserve that number exactly.

PHASE 4 — FINAL SELF-CHECK (fix before answering):
- Did I invent anything? Change dates/names/contact/links? Lose any metric? Add a technical term not in the base CV?
- Does every keyword with evidence appear in the CV with the JD's wording? Does every evidence quote exist verbatim in the base CV?
- Is profession exactly one of the listed options?
- Any bracket placeholders, banned phrases or em dashes? Any bullet starting with a weak verb?
- Are experience[] entries in the same order as the base CV?
- Is EVERY piece of visible text in {output_lang.upper()}?
- Does the JSON parse, and does it include "_ats.jdKeywords"?

BASE CV:
{cv_json}

JOB OFFER:
Title: {job_info.get("title", "")}
Company: {job_info.get("company", "")}
URL: {job_info.get("url", "")}

Description:
{description}

JSON SCHEMA:
{SCHEMA}"""

    messages = [{"role": "user", "content": prompt}]
    raw = _strip_fences(llm.ask(messages, label="Customización"))
    result = _parse_json_lenient(raw)
    if result is None:
        print("  [warn] JSON no parseable. Reintentando...")
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "El JSON tiene errores de formato. Devolvé únicamente el JSON corregido, sin texto adicional."},
        ]
        raw = _strip_fences(llm.ask(messages, label="Reintento"))
        result = _parse_json_lenient(raw)
        if result is None:
            raise ValueError(f"No se pudo parsear el JSON tras retry. Raw: {raw[:500]}")

    ats = result.pop("_ats", None) or {}
    keywords = _clean_keywords(ats.get("jdKeywords"), f"{job_info.get('title', '')}\n{description}")
    _enforce_invariants(result)
    return result, keywords


def _clean_keywords(raw, offer_text: str) -> list[dict]:
    """Valida las keywords del modelo: descarta las que no están en la oferta y
    las repetidas, y borra la evidencia que no sea una cita real del CV base."""
    cv_text = "\n".join(_strings({k: v for k, v in CV_BASE.items() if k != "personalInfo"}))
    cv_text += "\n" + CV_BASE.get("personalInfo", {}).get("summary", "")

    result, seen = [], set()
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, str):
            item = {"term": item}
        if not isinstance(item, dict):
            continue
        term = str(item.get("term") or "").strip()
        aliases = item.get("aliases")
        aliases = [a.strip() for a in aliases if isinstance(a, str) and a.strip()] if isinstance(aliases, list) else []
        kw = {"term": term, "aliases": aliases, "evidence": str(item.get("evidence") or "").strip()}
        if not term or term.lower() in seen or not any(contains(offer_text, f) for f in forms(kw)):
            continue
        seen.add(term.lower())
        if not contains_quote(cv_text, kw["evidence"]):
            kw["evidence"] = ""
        result.append(kw)
    return result


def _strings(value) -> list[str]:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [value] if isinstance(value, str) else []


def _enforce_invariants(result: dict) -> None:
    """Salvavidas en código para lo que el modelo no puede cambiar."""
    base_pi = CV_BASE.get("personalInfo", {})
    pi = result.setdefault("personalInfo", {})

    options = headline_options()
    if pi.get("profession") not in options:
        if pi.get("profession"):
            print(f"  [aviso] Headline '{pi.get('profession')}' no está en headlineOptions; uso el base.")
        pi["profession"] = base_pi.get("profession", options[0] if options else "")

    for key in ("fullName", "email", "phone", "city", "linkedin", "github", "website"):
        if key in base_pi:
            pi[key] = base_pi[key]

    base_links = {p.get("name"): p.get("link", "") for p in CV_BASE.get("projects", [])}
    for proj in result.get("projects", []):
        if proj.get("name") in base_links:
            proj["link"] = base_links[proj["name"]]


def _strip_fences(text: str) -> str:
    text = re.sub(r"^```(?:json)?\s*", "", text.strip())
    return re.sub(r"\s*```$", "", text)


def _parse_json_lenient(text: str):
    """Encuentra el primer objeto JSON válido en `text` y lo devuelve parseado.
    Ignora texto antes del primer `{` y después del `}` que lo cierra. Devuelve
    None si no encuentra ningún JSON parseable."""
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def generate_email_intro(job_info: dict) -> str:
    output_lang = resolve_language(job_info)
    name = CV_BASE.get("personalInfo", {}).get("fullName", "")

    prompt = f"""Write a short email body to send along with my CV for this job application. Language: {output_lang}.

RULES:
1. DO NOT invent experience, technologies, or achievements not in my CV.
2. Keep it 3-5 sentences max. Professional but human tone.
3. Structure: brief greeting → who I am (name, role) → why I'm interested in this specific position (mention 1 concrete detail from the JD) → mention that CV is attached → closing.
4. DO NOT use empty adjectives ("passionate", "proactive", "results-driven"). Be direct and specific. No em dashes.
5. Subject line: include the job title and my name.
6. Return ONLY the email text, no markdown, no commentary. Start with "Asunto:" or "Subject:" line, then a blank line, then the body.

My name: {name}
My CV (source of truth):
{json.dumps(CV_BASE, ensure_ascii=False)}

Job title: {job_info.get("title", "")}
Company: {job_info.get("company", "")}

Job description:
{job_info.get("description", "")[:MAX_JD_CHARS]}
"""
    text = llm.ask([{"role": "user", "content": prompt}], max_tokens=4000, label="Mail")
    text = re.sub(r"^```(?:\w+)?\s*", "", text)
    return re.sub(r"\s*```$", "", text)
