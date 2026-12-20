"""Capa de IA desacoplada del proveedor.

La aplicación funciona SIN ninguna API key gracias a los métodos de respaldo
(reglas + coincidencia de palabras clave). Cuando el usuario configura un
proveedor (OpenAI, Anthropic u Ollama), se usan modelos para parsear ofertas,
analizar compatibilidad y afinar redacciones, siempre con la restricción de
no inventar información fuera del perfil almacenado.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
EXAMPLE_PATH = BASE_DIR / "config.example.json"

# Vocabulario usado por el parser de respaldo y por el análisis sin IA.
SKILL_VOCAB = [
    "python", "java", "javascript", "typescript", "react", "angular", "vue",
    "node", "nodejs", "django", "flask", "fastapi", "spring", "sql", "postgres",
    "postgresql", "mysql", "mongodb", "redis", "aws", "azure", "gcp", "docker",
    "kubernetes", "linux", "git", "ci/cd", "devops", "rest api", "graphql",
    "html", "css", "tailwind", "pandas", "numpy", "machine learning", "ia",
    "excel", "power bi", "tableau", "sap", "salesforce", "seo", "crm", "erp",
    "agile", "scrum", "kanban", "jira", "liderazgo", "liderazgo de equipos",
    "comunicación", "trabajo en equipo", "resolución de problemas", "analítica",
    "gestión de proyectos", "atención al cliente", "ventas", "marketing",
    "finanzas", "contabilidad", "logística", "compras", "recursos humanos",
    "inglés", "español", "portugués", "francés", "alemán", "chino",
    "azure devops", "terraform", "excel avanzado", "powerpoint", "word",
]

LANG_NAMES = {
    "español": "Español", "espanol": "Español", "spanish": "Español",
    "inglés": "Inglés", "ingles": "Inglés", "english": "Inglés",
    "portugués": "Portugués", "portugues": "Portugués", "portuguese": "Portugués",
    "francés": "Francés", "frances": "Francés", "french": "Francés",
    "alemán": "Alemán", "aleman": "Alemán", "german": "Alemán",
    "italiano": "Italiano", "italian": "Italiano",
    "chino": "Chino", "mandarín": "Chino", "chinese": "Chino",
}

COUNTRIES = [
    "España", "México", "Argentina", "Colombia", "Chile", "Perú", "Peru",
    "Venezuela", "Ecuador", "Bolivia", "Uruguay", "Paraguay", "Panamá",
    "Costa Rica", "Guatemala", "Honduras", "El Salvador", "Nicaragua",
    "República Dominicana", "Cuba", "Puerto Rico", "Estados Unidos", "Canadá",
    "Brasil", "Portugal", "Francia", "Alemania", "Italia", "Reino Unido",
    "Irlanda", "Países Bajos", "Belgica", "Bélgica", "Suiza", "Suecia",
    "Noruega", "Dinamarca", "Finlandia", "Polonia", "Australia", "Nueva Zelanda",
    "Japón", "Corea del Sur", "China", "India", "Singapur", "Israel",
]

STOPWORDS = {
    "es": {"de", "la", "el", "los", "las", "un", "una", "que", "con", "para", "en", "por", "del", "se", "su", "y", "o", "al", "como", "más", "nos", "buscamos"},
    "en": {"the", "and", "for", "with", "you", "our", "we", "are", "this", "that", "from", "will", "have", "your", "role", "job", "team"},
    "pt": {"de", "a", "o", "os", "as", "um", "uma", "que", "com", "para", "em", "por", "do", "se", "su", "e", "no", "os"},
    "fr": {"de", "la", "le", "les", "un", "une", "que", "avec", "pour", "en", "par", "du", "se", "et", "des"},
    "de": {"der", "die", "das", "und", "mit", "für", "ein", "eine", "den", "dem", "des", "im", "zu", "wir"},
}


# ---------------------------------------------------------------- config ----

def load_config() -> dict[str, Any]:
    path = CONFIG_PATH if CONFIG_PATH.exists() else EXAMPLE_PATH
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {"provider": "none"}
    cfg.setdefault("provider", "none")
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def provider_status() -> dict[str, Any]:
    cfg = load_config()
    name = cfg.get("provider", "none")
    key = ""
    if name == "openai":
        key = cfg.get("openai", {}).get("api_key", "")
    elif name == "anthropic":
        key = cfg.get("anthropic", {}).get("api_key", "")
    active = name
    if name in ("openai", "anthropic") and not key:
        active = "none (falta API key)"
    elif name == "ollama":
        active = f"ollama ({cfg.get('ollama', {}).get('model', 'llama3.1')})"
    return {"configured": name, "active": active, "has_key": bool(key), "config_path": str(CONFIG_PATH)}


# ------------------------------------------------------------ proveedores ----

SYSTEM_GROUNDING = (
    "Eres un asistente de currículums. REGLA ABSOLUTA: no inventes, no exageres y no "
    "añadas datos que no estén literalmente en la información del candidato. Solo puedes "
    "reordenar, destacar y redactar de forma más clara lo que el candidato ya escribió. "
    "Devuelve SIEMPRE un objeto JSON válido, sin texto adicional ni markdown."
)


def _chat_json(system: str, user: str) -> dict[str, Any]:
    """Llama al proveedor configurado y devuelve un dict JSON."""
    cfg = load_config()
    name = cfg.get("provider", "none")
    if name == "openai":
        p = cfg.get("openai", {})
        if not p.get("api_key"):
            raise RuntimeError("Falta la API key de OpenAI")
        resp = requests.post(
            p.get("base_url", "https://api.openai.com/v1").rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {p['api_key']}", "Content-Type": "application/json"},
            json={
                "model": p.get("model", "gpt-4o-mini"),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            timeout=90,
        )
        data = resp.json()["choices"][0]["message"]["content"]
    elif name == "anthropic":
        p = cfg.get("anthropic", {})
        if not p.get("api_key"):
            raise RuntimeError("Falta la API key de Anthropic")
        resp = requests.post(
            p.get("base_url", "https://api.anthropic.com/v1").rstrip("/") + "/messages",
            headers={
                "x-api-key": p["api_key"],
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": p.get("model", "claude-3-5-haiku-latest"),
                "max_tokens": 4096,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            timeout=90,
        )
        data = resp.json()["content"][0]["text"]
    elif name == "ollama":
        p = cfg.get("ollama", {})
        resp = requests.post(
            p.get("base_url", "http://localhost:11434").rstrip("/") + "/api/chat",
            json={
                "model": p.get("model", "llama3.1"),
                "format": "json",
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "stream": False,
            },
            timeout=180,
        )
        data = resp.json()["message"]["content"]
    else:
        raise RuntimeError("Sin proveedor de IA configurado")
    return _extract_json(data)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                pass
    raise ValueError("El modelo no devolvió JSON válido")


# ------------------------------------------------------------ idioma ----

def detect_language(text: str) -> str:
    """Detecta el idioma de la oferta. Devuelve código ISO-ish: es/en/pt/fr/de."""
    try:
        result = _chat_json(
            "Detecta el idioma del texto. Devuelve JSON: {\"idioma\": \"es|en|pt|fr|de|otro\"}.",
            text[:4000],
        )
        code = str(result.get("idioma", "")).lower()[:2]
        if code in {"es", "en", "pt", "fr", "de"}:
            return code
    except Exception:
        pass
    words = re.findall(r"[a-zA-Záéíóúñüàèìòùç]+", text.lower())
    scores = {lang: 0 for lang in STOPWORDS}
    for w in words:
        for lang, stops in STOPWORDS.items():
            if w in stops:
                scores[lang] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "es"


# ------------------------------------------------------------ parse oferta ----

PARSE_SYSTEM = SYSTEM_GROUNDING + (
    " Extrae los datos de una oferta de empleo. Devuelve exactamente este JSON: "
    "{\"titulo\":\"\",\"empresa\":\"\",\"fecha_publicacion\":\"\",\"detalle\":\"\","
    "\"requisitos\":[],\"idiomas\":[],\"salario_publicado\":\"\",\"modalidad\":\"\","
    "\"lugar_pais\":\"\",\"paises_admitidos\":[]}. "
    "modalidad debe ser Remoto, Híbrido, En sitio o ''. "
    "No inventes: si un dato no aparece, deja el campo vacío. "
    "detalle = resumen de lo que pide la oferta, usando sus propias palabras."
)


def parse_job(text: str, url: str = "") -> dict[str, Any]:
    cleaned = (text or "").strip()
    if not cleaned and not url:
        return _empty_job()

    # 1) Si hay URL y no hay texto, intentamos descargar y extraer el texto visible.
    if url and not cleaned:
        try:
            cleaned = fetch_url_text(url)
        except Exception:
            cleaned = ""

    if not cleaned:
        out = _empty_job()
        out["url"] = url
        out["parse_error"] = "No se pudo extraer texto de la URL. Pega el contenido de la oferta manualmente."
        return out

    try:
        result = _chat_json(PARSE_SYSTEM, f"URL: {url}\n\nTEXTO DE LA OFERTA:\n{cleaned[:20000]}")
        result = _normalize_job(result)
        result["texto_extraido"] = cleaned
        result["url"] = url
        result["metodo"] = "IA"
        return result
    except Exception:
        result = _rule_parse(cleaned)
        result["texto_extraido"] = cleaned
        result["url"] = url
        result["metodo"] = "reglas (sin IA)"
        return result


def fetch_url_text(url: str) -> str:
    from bs4 import BeautifulSoup

    headers = {"User-Agent": "Mozilla/5.0 (compatible; JobFinder/1.0)"}
    resp = requests.get(url, headers=headers, timeout=25)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines)[:30000]


def _empty_job() -> dict[str, Any]:
    return {
        "titulo": "", "empresa": "", "fecha_publicacion": "", "detalle": "",
        "requisitos": [], "idiomas": [], "salario_publicado": "",
        "modalidad": "", "lugar_pais": "", "paises_admitidos": [], "url": "",
    }


def _normalize_job(raw: dict[str, Any]) -> dict[str, Any]:
    out = _empty_job()
    for k in out:
        if k in raw and raw[k] not in (None, "", [], {}):
            out[k] = raw[k]
    for k in ("requisitos", "idiomas", "paises_admitidos"):
        v = out[k]
        if isinstance(v, str):
            out[k] = [x.strip() for x in re.split(r"[,;\n]", v) if x.strip()]
        elif not isinstance(v, list):
            out[k] = []
    if out["modalidad"]:
        m = str(out["modalidad"]).lower()
        if "remot" in m or "remote" in m:
            out["modalidad"] = "Remoto"
        elif "hibrid" in m or "hybrid" in m:
            out["modalidad"] = "Híbrido"
        elif "sit" in m or "presencial" in m or "onsite" in m or "oficina" in m:
            out["modalidad"] = "En sitio"
    return out


def _rule_parse(text: str) -> dict[str, Any]:
    """Parser determinista sin IA. Extrae lo que puede y nunca inventa."""
    out = _empty_job()
    lines = [ln.strip(" •-*–\t") for ln in text.splitlines() if ln.strip()]
    low = text.lower()

    # Título: líneas cercanas a etiquetas típicas o la primera línea razonable.
    for pattern in [
        r"(?:puesto|cargo|job title|posición|position|título)\s*[:\-]\s*(.+)",
        r"(?:se busca|buscamos|we are looking for)\s+(?:un|una|a|an)?\s*(.+)",
    ]:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            out["titulo"] = m.group(1).strip()[:120]
            break
    if not out["titulo"]:
        for ln in lines[:8]:
            if 4 < len(ln) < 90 and not re.search(r"@|http|tel|\d{3,}", ln):
                out["titulo"] = ln
                break

    m = re.search(r"(?:empresa|company)\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if m:
        out["empresa"] = m.group(1).strip()[:120]

    # Fecha de publicación.
    m = re.search(
        r"(?:publicad|publicado|posted|fecha)[^\n]{0,20}?(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|\d{1,2}\s+de\s+\w+\s+de\s+\d{4})",
        text, re.IGNORECASE,
    )
    if m:
        out["fecha_publicacion"] = m.group(1)

    # Requisitos: líneas con viñetas o vocab tecnológico, tras apartado de requisitos.
    req_section = re.search(
        r"(requisitos|requirements|requerimientos|what you|perfil|qualifications)[\s\S]{0,6000}",
        text, re.IGNORECASE,
    )
    source = req_section.group(0) if req_section else text
    reqs: list[str] = []
    for ln in source.splitlines():
        ln = ln.strip(" •-*–\t")
        skip = ("requisitos", "requirements", "salario", "salary", "sueldo", "remoto",
                "remote", "ubicación", "ubicacion", "modalidad", "fecha", "posted", "empresa")
        if 4 < len(ln) < 200 and not ln.lower().startswith(skip):
            reqs.append(ln)
    for skill in SKILL_VOCAB:
        if skill in low and skill not in [r.lower() for r in reqs]:
            reqs.append(skill)
    out["requisitos"] = list(dict.fromkeys(reqs))[:30]

    # Idiomas.
    langs: list[str] = []
    for key, value in LANG_NAMES.items():
        if key in low and value not in langs:
            langs.append(value)
    out["idiomas"] = langs[:8]

    # Salario.
    m = re.search(
        r"(?:salario|salary|sueldo|compensación|remuneración|pago)[^\n]{0,40}?([\d.,]+\s*(?:€|\$|£|USD|EUR|GBP|MXN|COP|ARS|CLP|PEN)?\s*(?:k|mil|millones)?(?:\s*[-–a]\s*[\d.,]+\s*(?:€|\$|£)?)?)",
        text, re.IGNORECASE,
    )
    if m:
        out["salario_publicado"] = m.group(1).strip()
    else:
        m = re.search(r"([\d.,]{4,}\s*(?:€|\$|£|USD|EUR|MXN|COP|ARS|CLP|PEN))", text)
        if m:
            out["salario_publicado"] = m.group(1).strip()

    # Modalidad.
    if re.search(r"\bremot|remote|teletrabajo|work from home|100% en casa", low):
        out["modalidad"] = "Remoto"
    elif re.search(r"h[ií]brid|hybrid", low):
        out["modalidad"] = "Híbrido"
    elif re.search(r"en sitio|presencial|onsite|on-site|de oficina", low):
        out["modalidad"] = "En sitio"

    # País de la oferta y países admitidos.
    found = [c for c in COUNTRIES if c.lower() in low]
    admit_section = re.search(r"(pa[ií]ses admitidos|allowed countries|ubicaciones permitidas|elegible en)[\s\S]{0,300}", text, re.IGNORECASE)
    if admit_section:
        seg = admit_section.group(0)
        admitted = [c for c in COUNTRIES if c.lower() in seg.lower()]
        out["paises_admitidos"] = admitted
        other = [c for c in found if c not in admitted]
        out["lugar_pais"] = other[0] if other else (found[0] if found else "")
    else:
        out["lugar_pais"] = found[0] if found else ""

    out["detalle"] = "\n".join(lines[:25])[:2500]
    return out


# ------------------------------------------------------- análisis / match ----

def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-záéíóúñü0-9+#./-]+", str(text).lower())
    clean = (w.strip(".-/+#") for w in words)
    return {w for w in clean if len(w) > 2 and w not in STOPWORDS.get("es", set()) and w not in STOPWORDS.get("en", set())}


def analyze_match(profile: dict[str, Any], experiencias: list[dict[str, Any]], job: dict[str, Any], skills: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Calcula compatibilidad sin inventar. Devuelve JSON con score y evidencias."""
    try:
        payload = {
            "perfil": {
                "titulo": profile.get("titulo", ""),
                "resumen": profile.get("resumen", ""),
                "experiencias": [
                    {
                        "cargo": e.get("cargo", ""),
                        "logros": e.get("logros", []),
                        "skills": e.get("skills", []),
                    } for e in experiencias
                ],
                "skills": [s.get("nombre", "") for s in (skills or [])],
            },
            "oferta": {
                "titulo": job.get("titulo", ""),
                "requisitos": job.get("requisitos", []),
                "detalle": job.get("detalle", ""),
                "idiomas": job.get("idiomas", []),
            },
        }
        result = _chat_json(
            SYSTEM_GROUNDING + (
                " Evalúa la compatibilidad entre el perfil y la oferta. Devuelve JSON: "
                "{\"score\":0-100,\"coincidencias\":[],\"faltantes\":[],\"consejos\":[],\"resumen_sugerido\":\"\"}. "
                "coincidencias = requisitos que SÍ están en el perfil (cita el texto del perfil). "
                "faltantes = requisitos que NO están en el perfil. "
                "consejos = acciones concretas para mejorar el CV usando SOLO datos existentes. "
                "resumen_sugerido = resumen usando únicamente información literal del perfil. "
                "No inventes nunca."
            ),
            json.dumps(payload, ensure_ascii=False),
        )
        score = int(result.get("score", 0))
        result["score"] = max(0, min(100, score))
        result["metodo"] = "IA"
        return result
    except Exception:
        return _rule_analyze(profile, experiencias, job, skills or [])


def _rule_analyze(profile, experiencias, job, skills) -> dict[str, Any]:
    job_text = " ".join([
        job.get("titulo", ""), job.get("detalle", ""),
        " ".join(job.get("requisitos", []) or []),
        " ".join(job.get("idiomas", []) or []),
    ])
    job_tokens = _tokens(job_text)

    profile_parts = [profile.get("titulo", ""), profile.get("resumen", "")]
    for e in experiencias:
        profile_parts.append(e.get("cargo", ""))
        profile_parts.extend(e.get("logros", []) or [])
        profile_parts.extend(e.get("skills", []) or [])
    profile_parts.extend(s.get("nombre", "") for s in skills)
    profile_tokens = _tokens(" ".join(profile_parts))

    matched = sorted(job_tokens & profile_tokens)
    missing = sorted(job_tokens - profile_tokens)

    # Priorizar vocab conocido para que la salida sea legible.
    matched_label = [s for s in SKILL_VOCAB if any(s.split()[0] in m for m in matched)]
    matched_label = list(dict.fromkeys(matched_label)) or matched[:15]
    missing_label = [s for s in SKILL_VOCAB if any(s.split()[0] in m for m in missing)]
    missing_label = list(dict.fromkeys(missing_label)) or missing[:15]

    denom = max(len(job_tokens), 1)
    score = round(100 * len(matched) / denom)
    score = max(5, min(95, score))

    return {
        "score": score,
        "coincidencias": matched_label[:20],
        "faltantes": missing_label[:20],
        "consejos": [
            "Destaca en el CV las experiencias y logros que contienen: " + ", ".join(matched_label[:6]) + "."
            if matched_label else "Revisa si hay experiencia previa relacionada con el cargo.",
            "Ordena los logros más relevantes primero (el generador ya lo hace).",
            "No añadas habilidades que no tengas: la plantilla solo usa tus datos.",
        ],
        "resumen_sugerido": profile.get("resumen", ""),
        "metodo": "reglas (sin IA)",
    }


# ---------------------------------------------------------- afinar texto ----

def improve_bullet(text: str, context: str = "") -> dict[str, Any]:
    """Reescribe un logro para expresarlo mejor SIN cambiar los hechos."""
    try:
        result = _chat_json(
            SYSTEM_GROUNDING + (
                " Reescribe el siguiente logro para que comunique mejor su valor, manteniendo "
                "TODOS los hechos, cifras y palabras clave originales. No añadas nada. "
                "Devuelve JSON: {\"texto\":\"...\", \"nota\":\"\"}."
            ),
            f"Contexto del cargo: {context}\n\nLogro original: {text}",
        )
        return {"texto": str(result.get("texto", text)).strip() or text, "nota": str(result.get("nota", "")), "metodo": "IA"}
    except Exception as e:
        return {"texto": text, "nota": f"Sin IA configurada: {e}. El texto se dejó igual.", "metodo": "reglas"}
