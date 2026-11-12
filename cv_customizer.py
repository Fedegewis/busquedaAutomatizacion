import json
import re
from pathlib import Path
from anthropic import Anthropic

client = Anthropic()

CV_BASE = json.loads(Path("cv_base.json").read_text(encoding="utf-8"))

SCHEMA = """{
  "personalInfo": {
    "fullName": "string",
    "profession": "string  (DO NOT CHANGE — copy verbatim from base CV)",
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
      "jobTitle": "string  (no cambiar)",
      "company": "string  (no cambiar)",
      "startDate": "YYYY-MM",
      "endDate": "YYYY-MM o string vacío si sigue en el rol",
      "current": "boolean",
      "description": "string  (bullets with •, separated by \\n, reordered by relevance. In the OUTPUT LANGUAGE)"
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
      "description": "string  (max 2 projects, most relevant to the offer. In the OUTPUT LANGUAGE)",
      "link": "string"
    }
  ],
  "skills": [
    { "category": "string  (translate to OUTPUT LANGUAGE; do not change structure)",
      "items":    ["string  (reorder by relevance to offer; do not invent technologies)"] }
  ],
  "languages": [
    { "id": "string", "language": "string", "level": "string" }
  ],
  "certifications": [],
  "references": []
}"""


def _detect_english(title: str, description: str) -> bool:
    sample = f"{title} {description[:500]}".lower()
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


def customize_cv(job_info: dict) -> dict:
    cv_json = json.dumps(CV_BASE, ensure_ascii=False, indent=2)

    lang_override = job_info.get("lang_override")
    if lang_override:
        output_lang = lang_override
        is_english = output_lang == "English"
    else:
        is_english = _detect_english(job_info.get("title", ""), job_info.get("description", ""))
        output_lang = "English" if is_english else "Spanish"
    print(f"  Idioma del CV: {output_lang}")

    prompt = f"""You are a senior CV writer specialized in tech and ATS optimization. Customize the base CV to maximize match with the job offer without inventing anything.

OUTPUT LANGUAGE: {output_lang}. ALL visible text in the CV (summary, bullets, project descriptions, degree names, skill category names) MUST be written in {output_lang}. This is non-negotiable.

INVIOLABLE RULES:
1. DO NOT INVENT technologies, experience, companies, titles, projects, achievements. If the offer asks for something not in the CV, DO NOT mention it.
2. DO NOT alter dates, company names, real titles, contact data (email/phone/city/linkedin/github/website).
3. PRESERVE METRICS from the CV verbatim ("40-60%", "+3 APIs"). Do not round or rephrase.
4. DO NOT remove experiences, education, or skill categories. DO NOT reorder experience[] entries — keep them in the exact same order as the base CV (reverse chronological: most recent job first). You may reorder bullets WITHIN each experience, but never move an experience entry to a different position.
5. DO NOT inflate seniority: assertive/technical register OK; titles "Senior/Lead/Staff/Architect" only if real.
6. Return ONLY valid JSON, no markdown, no extra text.

LANGUAGE RULES for {output_lang} output:
  - Translate to {output_lang}: summary, experience[].description (bullets), projects[].description, education[].degree (e.g. "Ingeniería en Informática (en curso)" → "Computer Engineering (in progress)"), skills[].category (e.g. "Lenguajes" → "Languages", "Bases de Datos" → "Databases", "Frameworks & Herramientas" → "Frameworks & Tools").
  - DO NOT translate: proper nouns (companies, technologies, institutions), contact data.
  - languages[]: if {output_lang} is English, translate language names and levels to English (e.g. "Inglés" → "English", "Intermedio (B1/B2)" → "Intermediate (B1/B2)", "Básico" → "Basic", "Nativo" → "Native"). If {output_lang} is Spanish, keep as-is.
  - If {output_lang} is Spanish, keep everything in Spanish.

PHASE 1 — GAP ANALYSIS (mental, do not output):
1. Extract the 5 most critical skills/technologies/responsibilities from the JD.
2. For each: [MATCH] if literal in CV | [ADJACENT] if there's a genuine analogue (e.g. JD asks Golang and you have concurrent Java; JD asks RAG and you have OpenAI + data pipelines) | [GAP] if nothing equivalent.
3. Decision: [MATCH]→emphasize. [ADJACENT]→reframe real experience as ADJACENT CAPABILITY. OK formulas: "solid foundation in X applicable to Y", "architectures analogous to Y", "X knowledge transferable to Y". FORBIDDEN: "experience in Y", "proficiency in Y", "worked with Y". [GAP]→silence.

PHASE 2 — SECTION EDITING:

profession: DO NOT change. Copy the exact value from the base CV, even if it doesn't match the JD title. Never use the JD title here (avoids inflating seniority or lying about current role).

summary (3-4 sentences, ~350-500 chars): concrete, specific. Start with role + real years. Include 3-5 keywords from Top-5 (MATCH literal, ADJACENT with framing). Close with value to team/product. MUST be in {output_lang}.

experience[]: KEEP THE SAME ORDER as the base CV (reverse chronological — most recent first). NEVER move a job to a different position in the array.
experience[].description — MANDATORY STAR FORMULA per bullet:
  [Strong verb] + [Tech/Tool] + [Context/Architecture/Scale] + [Result/Metric]
  {"Verbs (English): Designed, Implemented, Architected, Optimized, Scaled, Refactored, Migrated, Automated, Instrumented, Integrated, Orchestrated, Reduced, Accelerated. Avoid: Helped, Assisted, Participated in." if is_english else "Verbs (Spanish): Diseñé, Implementé, Arquitecturé, Optimicé, Escalé, Refactoricé, Migré, Automaticé, Instrumenté, Integré, Orquesté, Reduje, Aceleré. Avoid: Ayudé, Colaboré en, Participé de."}
  ALL bullets MUST be written in {output_lang}.
  METRICS: if the original bullet has a metric → copy it VERBATIM. If not → leave the bullet qualitative. FORBIDDEN to invent metrics, estimate, or leave placeholders like "[X%]", "[X APIs]", "[X ms]", "[N users]", "[TBD]", "[fill in]" — no bracketed markers. If there's no real number in the base CV, no number appears in output.
  KEYWORD INJECTION (hard rule): you may ONLY (a) replace a base CV term with the JD's synonym when they refer to the same thing (e.g. "APIs externas" → "REST APIs" if the JD says "REST" and the integrated APIs were REST); (b) reorder bullets putting the most relevant first; (c) reframe bullet language with stronger verbs. FORBIDDEN to add technical nouns, tools, patterns, practices, acronyms, or concepts not already in the base CV — even if the JD mentions them and "it makes sense". You cannot add "retries", "circuit breakers", "rate limiting", "observability", "event-driven", "RAG", "agents", "resilience", "idempotency" or any other technical term if that word does not already appear in some bullet, project, or skill of the base CV. VALID example: "Integré +3 APIs externas" → "Integrated +3 external REST APIs" (if JD asks REST and the APIs were REST). INVALID example: adding "applying retries and timeouts" if those words aren't in the base CV, even if plausible. When in doubt: don't add it.
  REORDER: most relevant first. Same number of bullets. Format "• " + "\\n". Wording change: 20-40% per bullet.

projects[]: reorder by relevance. Apply STAR + keyword injection. Only exclude if CLEARLY irrelevant. Descriptions MUST be in {output_lang}.

skills[]: {"translate category names to English (e.g. 'Lenguajes'→'Languages', 'Bases de Datos'→'Databases', 'Frameworks & Herramientas'→'Frameworks & Tools')" if is_english else "keep category names in Spanish"}. DO NOT add new categories or items. Within each category, reorder putting MATCH and ADJACENT first.

Other fields: education[].degree {"must be translated to English (e.g. 'Ingeniería en Informática (en curso)'→'Computer Engineering (in progress)')" if is_english else "stays in Spanish"}, institution is NEVER translated. languages[], certifications, references, personalInfo except summary: copy without changes.

PHASE 3 — TONE AND LENGTH:
Senior/tech-lead register: assertive, technical, architecture/scalability/performance-oriented. {"Simple past tense ('Designed', 'Implemented')." if is_english else "Pretérito perfecto simple ('Diseñé')."} No hedging ("tried to", "helped with"), no empty adjectives ("passionate", "proactive", "team player").
Target length 1 A4 page: summary 350-500 chars; 3-5 bullets per experience, 120-180 chars each; projects 2-3 sentences.

ADDITIONAL RULES:
- The summary says "4+ años" / "4+ years". PRESERVE this metric exactly — never change it to "3+" or any other number.
- In English output, write numbers before the plus sign: "3+ APIs", "4+ years" — NEVER "+3 APIs" or "+4 years".
- In Spanish output, the convention is also "3 APIs" or "4+ años" — avoid the "+3" prefix form.
- Education: if the degree says "Graduación esperada" or "Expected graduation", preserve that phrasing — do NOT replace it with "Present" or "Actualidad" or "(en curso)/(in progress)".
- DO NOT add generic filler phrases like "applicable to complex feature delivery in SCRUM environments" or similar copy-paste-from-JD language. If Scrum/Agile experience is relevant, mention it concretely in an experience bullet ("worked in 2-week Scrum sprints" etc.), not as a summary qualifier.
- Section order in output JSON: personalInfo, experience, projects, skills, education, languages, certifications, references.

PHASE 4 — FINAL SELF-CHECK (reject and rewrite if anything fails):
- Did I invent anything? Did I change dates/names/contact? Did I lose any metric?
- Are there brackets like "[X%]", "[X APIs]", "[TBD]" in the output? → NONE allowed. If found, rewrite that bullet as qualitative.
- Did I add any technical noun/acronym/pattern (e.g. retries, circuit breakers, RAG, observability, event-driven, agents) not literally in the base CV? → if yes, remove it.
- Are ADJACENT items framed as adjacent capability, without saying "experience in Y"?
- Do bullets follow STAR? Register without false seniority? profession copied verbatim from base CV? JSON parses?
- Are experience[] entries in the SAME ORDER as the base CV (reverse chronological)? If not, fix the order now.
- IS EVERY PIECE OF VISIBLE TEXT IN {output_lang.upper()}? If not, fix it now.
- Does the summary preserve "4+ años/years"? Are numbers written as "3+" not "+3"? Is the education graduation phrasing preserved?

CV BASE:
{cv_json}

OFERTA:
Título: {job_info.get("title", "")}
Empresa: {job_info.get("company", "")}
URL: {job_info.get("url", "")}

Descripción:
{job_info.get("description", "")[:2500]}

ESQUEMA JSON:
{SCHEMA}"""

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    total_in, total_out = response.usage.input_tokens, response.usage.output_tokens

    raw = _extract_text(response).strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    result = _parse_json_lenient(raw)
    if result is None:
        # Fallback: reintento explícito solo si el parser tolerante no pudo
        print(f"  [warn] JSON no parseable ni con extractor tolerante. Reintentando...")
        response2 = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=4096,
            messages=[
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "El JSON tiene errores de formato. Devolvé únicamente el JSON corregido, sin texto adicional."},
            ],
        )
        total_in += response2.usage.input_tokens
        total_out += response2.usage.output_tokens
        raw2 = _extract_text(response2).strip()
        raw2 = re.sub(r"^```(?:json)?\s*", "", raw2)
        raw2 = re.sub(r"\s*```$", "", raw2)
        result = _parse_json_lenient(raw2)
        if result is None:
            raise ValueError(f"No se pudo parsear el JSON tras retry. Raw: {raw2[:500]}")

    # Salvavidas: profession NUNCA se altera, aunque el modelo lo intente.
    base_profession = CV_BASE.get("personalInfo", {}).get("profession", "")
    if base_profession and isinstance(result, dict):
        result.setdefault("personalInfo", {})["profession"] = base_profession

    # Costo Haiku 4.5: $1/M input, $5/M output
    cost = (total_in / 1_000_000) * 1.0 + (total_out / 1_000_000) * 5.0
    print(f"  Tokens: {total_in} in / {total_out} out — Costo: ${cost:.4f} USD")
    return result


def _parse_json_lenient(text: str):
    """Encuentra el primer objeto JSON válido en `text` y lo devuelve parseado.
    Ignora texto antes del primer `{` y después del `}` que lo cierra. Devuelve
    None si no encuentra ningún JSON parseable."""
    if not text:
        return None
    # Intento directo primero (caso feliz)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Buscar primer '{' y su matching '}' respetando strings/escapes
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
                candidate = text[start:i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    return None
    return None


def generate_email_intro(job_info: dict) -> str:
    lang_override = job_info.get("lang_override")
    if lang_override:
        output_lang = lang_override
    else:
        is_english = _detect_english(job_info.get("title", ""), job_info.get("description", ""))
        output_lang = "English" if is_english else "Spanish"
    name = CV_BASE.get("personalInfo", {}).get("fullName", "")

    prompt = f"""Write a short email body to send along with my CV for this job application. Language: {output_lang}.

RULES:
1. DO NOT invent experience, technologies, or achievements not in my CV.
2. Keep it 3-5 sentences max. Professional but human tone.
3. Structure: brief greeting → who I am (name, role) → why I'm interested in this specific position (mention 1 concrete detail from the JD) → mention that CV is attached → closing.
4. DO NOT use empty adjectives ("passionate", "proactive"). Be direct and specific.
5. Subject line: include the job title and my name.
6. Return ONLY the email text, no markdown, no commentary. Start with "Asunto:" or "Subject:" line, then a blank line, then the body.

My name: {name}
Job title: {job_info.get("title", "")}
Company: {job_info.get("company", "")}

Job description (excerpt):
{job_info.get("description", "")[:1500]}
"""

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )

    total_in, total_out = response.usage.input_tokens, response.usage.output_tokens
    cost = (total_in / 1_000_000) * 1.0 + (total_out / 1_000_000) * 5.0
    print(f"  Tokens: {total_in} in / {total_out} out — Costo: ${cost:.4f} USD")

    text = _extract_text(response).strip()
    text = re.sub(r"^```(?:\w+)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text


def _extract_text(response) -> str:
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)
