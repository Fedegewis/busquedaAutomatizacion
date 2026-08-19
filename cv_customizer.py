import json
import re
from pathlib import Path
from anthropic import Anthropic

client = Anthropic()

CV_BASE = json.loads(Path("cv_base.json").read_text(encoding="utf-8"))

SCHEMA = """{
  "personalInfo": {
    "fullName": "string",
    "profession": "string  (NO CAMBIAR — copiar verbatim del CV base)",
    "email": "string  (no cambiar)",
    "phone": "string  (no cambiar)",
    "city": "string  (no cambiar)",
    "linkedin": "string  (no cambiar)",
    "github": "string  (no cambiar)",
    "website": "string  (no cambiar)",
    "summary": "string  (3-4 oraciones/sentences, específico para esta oferta, con keywords de la descripción. En el idioma de la oferta)"
  },
  "experience": [
    {
      "id": "string",
      "jobTitle": "string  (no cambiar)",
      "company": "string  (no cambiar)",
      "startDate": "YYYY-MM",
      "endDate": "YYYY-MM o string vacío si sigue en el rol",
      "current": "boolean",
      "description": "string  (bullets con •, separados por \\n, reordenados por relevancia a la oferta. En el idioma de la oferta)"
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
  "skills": [
    { "category": "string  (traducir al idioma de la oferta; no cambiar la estructura)",
      "items":    ["string  (reordenar por relevancia a la oferta; no inventar tecnologías)"] }
  ],
  "languages": [
    { "id": "string", "language": "string", "level": "string" }
  ],
  "certifications": [],
  "references": []
}"""


def customize_cv(job_info: dict) -> dict:
    cv_json = json.dumps(CV_BASE, ensure_ascii=False, indent=2)

    prompt = f"""Sos CV writer senior, especializado en tech y optimización ATS. Customizá el CV base para maximizar match con la oferta, sin inventar nada.

REGLAS INVIOLABLES:
1. NO INVENTAR tecnologías, experiencia, empresas, títulos, proyectos, logros. Si la oferta pide algo que no está en el CV, NO lo menciones.
2. NO alterar fechas, nombres de empresas, títulos reales, datos de contacto (email/teléfono/city/linkedin/github/website).
3. PRESERVAR MÉTRICAS del CV verbatim ("40-60%", "+3 APIs"). No redondear ni reformular.
4. NO remover experiencias, educación ni categorías de skills. Solo reordenar/adaptar.
5. NO inflar seniority: registro asertivo/técnico OK; títulos "Senior/Lead/Staff/Architect" solo si son reales.
6. Devolvé SOLO JSON válido, sin markdown ni texto extra.

IDIOMA: detectá el idioma de la oferta. Si es inglés, TODO el texto visible del CV debe estar en inglés:
  - summary, experience[].description (bullets), projects[].description, education[].degree (ej: "Ingeniería en Informática (en curso)" → "Computer Engineering (in progress)"), skills[].category (ej: "Lenguajes" → "Languages", "Bases de Datos" → "Databases", "Frameworks & Herramientas" → "Frameworks & Tools").
  - NO traducir: nombres propios (empresas, tecnologías, instituciones), datos de contacto, languages[] (esa sección se copia tal cual).
  Si es español, dejá todo en español.

FASE 1 — GAP ANALYSIS (mental, no emitir):
1. Extraé las 5 skills/tecnologías/responsabilidades más críticas del JD.
2. Para cada una: [MATCH] si está literal en el CV | [ADJACENT] si hay algo análogo genuino (ej: pide Golang y tenés Java concurrente; pide RAG y tenés OpenAI + data pipelines) | [GAP] si no hay nada equivalente.
3. Decisión: [MATCH]→enfatizar. [ADJACENT]→reencuadrar experiencia real con framing de CAPACIDAD ADYACENTE. Fórmulas OK: "sólida base de X aplicable a Y", "arquitecturas análogas a Y", "conocimientos de X con transferibilidad a Y". PROHIBIDAS: "experiencia en Y", "manejo de Y", "trabajé con Y". [GAP]→silencio.

FASE 2 — EDICIÓN POR SECCIÓN:

profession: NO cambiar. Copiá el valor exacto del CV base, aunque no coincida con el título de la oferta. Nunca uses el título del JD acá (evita inflar seniority o mentir sobre el rol actual).

summary (3-4 oraciones, ~350-500 chars): concreto, específico. Empezá con rol + años reales. Incluí 3-5 keywords del Top-5 (MATCH literal, ADJACENT con framing). Cerrá con valor al equipo/producto.

experience[].description — FÓRMULA STAR OBLIGATORIA por bullet:
  [Verbo fuerte] + [Tech/Herramienta] + [Contexto/Arquitectura/Escala] + [Resultado/Métrica]
  Verbos (español): Diseñé, Implementé, Arquitecturé, Optimicé, Escalé, Refactoricé, Migré, Automaticé, Instrumenté, Integré, Orquesté, Reduje, Aceleré. Evitá: Ayudé, Colaboré en, Participé de.
  Verbos (inglés, si la oferta es en inglés): Designed, Implemented, Architected, Optimized, Scaled, Refactored, Migrated, Automated, Instrumented, Integrated, Orchestrated, Reduced, Accelerated. Avoid: Helped, Assisted, Participated in.
  MÉTRICAS: si el bullet original tiene una métrica → copiala VERBATIM. Si no la tiene → dejá el bullet cualitativo. PROHIBIDO inventar métricas, estimar, o dejar placeholders tipo "[X%]", "[X APIs]", "[X ms]", "[N usuarios]", "[TBD]", "[completar]" — ningún corchete con marcador. Si no hay número real en el CV base, no aparece número en el output.
  KEYWORD INJECTION (regla dura): SOLO podés (a) reemplazar un término del CV base por el sinónimo que usa el JD cuando refieren a lo mismo (ej. "APIs externas" → "APIs REST" si el JD dice "REST" y las que integraste eran REST); (b) reordenar bullets para poner primero los más relevantes al JD; (c) reencuadrar el lenguaje del bullet usando verbos más fuertes. PROHIBIDO agregar sustantivos técnicos, herramientas, patrones, prácticas, siglas o conceptos que no estén ya en el CV base — aunque el JD los mencione y "tenga sentido". No podés agregar "retries", "circuit breakers", "rate limiting", "observabilidad", "event-driven", "RAG", "agentes", "resiliencia", "idempotencia" ni ningún otro término técnico si esa palabra no aparece ya en algún bullet, proyecto o skill del CV base. Ejemplo VÁLIDO: "Integré +3 APIs externas" → "Integré +3 APIs REST externas" (si el JD pide REST y las APIs lo eran). Ejemplo INVÁLIDO: agregar "aplicando retries y timeouts" si esas palabras no están en el CV base, aunque sea plausible que lo hayas hecho. Ante la duda: no lo agregues.
  REORDER: primero los más relevantes. Mismo número de bullets. Formato "• " + "\\n". Cambio de wording: 20-40% por bullet.

projects[]: reordená por relevancia. Aplicá STAR + keyword injection. Solo excluí si es CLARAMENTE irrelevante.

skills[]: traducí los nombres de categoría al idioma de la oferta (ej: "Lenguajes"→"Languages"), NO agregues categorías ni items nuevos. Dentro de cada categoría, reordená poniendo primero MATCH y ADJACENT.

Otros campos: education[].degree se traduce al idioma de la oferta (ej: "Ingeniería en Informática (en curso)"→"Computer Engineering (in progress)"), institution NO se traduce. languages[], certifications, references, personalInfo excepto summary: copiar sin cambios.

FASE 3 — TONO Y LONGITUD:
Registro senior/tech-lead: asertivo, técnico, orientado a arquitectura/escalabilidad/performance. Pretérito perfecto simple ("Diseñé"). Sin hedging ("intenté", "ayudé a"), sin adjetivos vacíos ("apasionado", "proactivo", "team player").
Longitud target 1 página A4: summary 350-500 chars; 3-5 bullets por experiencia, 120-180 chars c/u; proyectos 2-3 oraciones.

FASE 4 — SELF-CHECK final (rechazar y reescribir si algo falla):
- ¿Inventé algo? ¿Cambié fechas/nombres/contacto? ¿Perdí alguna métrica?
- ¿Hay corchetes tipo "[X%]", "[X APIs]", "[TBD]" en el output? → NO puede haber ninguno. Si aparece, reescribí ese bullet como cualitativo.
- ¿Agregué algún sustantivo/sigla/patrón técnico (ej: retries, circuit breakers, RAG, observabilidad, event-driven, agentes) que no esté literalmente en el CV base? → si sí, quitalo.
- ¿Los ADJACENT están framedos como capacidad adyacente, sin decir "experiencia en Y"?
- ¿Bullets siguen STAR? ¿Registro sin seniority falsa? ¿profession copiado verbatim del CV base? ¿JSON parsea?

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


def _extract_text(response) -> str:
    """Concatena todos los bloques de texto de la respuesta, ignorando bloques
    de thinking u otros tipos que no traen texto."""
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)
