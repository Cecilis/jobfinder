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

BUILTIN_DEFAULTS: dict[str, tuple[str, str, str]] = {
    # proveedor: (estilo de API, URL base, modelo)
    "openai": ("openai", "https://api.openai.com/v1", "gpt-4o-mini"),
    "anthropic": ("anthropic", "https://api.anthropic.com/v1", "claude-3-5-haiku-latest"),
    "ollama": ("ollama", "http://localhost:11434", "llama3.1"),
}

# Catálogo usado por el asistente "Conectar". Cada entrada sabe qué página abrir
# para obtener la key y con qué valores precargar el formulario.
PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "openai", "name": "OpenAI", "builtin": True, "style": "openai",
        "key_url": "https://platform.openai.com/api-keys",
        "docs_url": "https://platform.openai.com/docs/api-reference",
        "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "needs_key": True,
    },
    {
        "id": "anthropic", "name": "Anthropic", "builtin": True, "style": "anthropic",
        "key_url": "https://console.anthropic.com/settings/keys",
        "docs_url": "https://docs.anthropic.com/en/api/overview",
        "base_url": "https://api.anthropic.com/v1", "model": "claude-3-5-haiku-latest", "needs_key": True,
    },
    {
        "id": "gemini", "name": "Gemini", "builtin": False, "style": "openai",
        "key_url": "https://aistudio.google.com/apikey",
        "docs_url": "https://ai.google.dev/gemini-api/docs/openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash", "needs_key": True,
    },
    {
        "id": "ollama", "name": "Ollama (local)", "builtin": True, "style": "ollama",
        "key_url": "https://ollama.com/download",
        "docs_url": "https://docs.ollama.com/api",
        "base_url": "http://localhost:11434", "model": "llama3.1", "needs_key": False,
    },
]


def load_config() -> dict[str, Any]:
    path = CONFIG_PATH if CONFIG_PATH.exists() else EXAMPLE_PATH
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {"provider": "none"}
    cfg.setdefault("provider", "none")
    cfg.setdefault("custom", [])
    if not isinstance(cfg["custom"], list):
        cfg["custom"] = []
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def resolve_provider(cfg: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Devuelve la configuración normalizada del motor activo (integrado o personalizado)."""
    cfg = cfg or load_config()
    name = str(cfg.get("provider", "none"))
    if name in BUILTIN_DEFAULTS:
        style, default_url, default_model = BUILTIN_DEFAULTS[name]
        p = cfg.get(name, {}) or {}
        return {
            "id": name,
            "label": name.capitalize(),
            "style": style,
            "base_url": str(p.get("base_url") or default_url).rstrip("/"),
            "model": str(p.get("model") or default_model),
            "api_key": str(p.get("api_key") or ""),
            "timeout": int(p.get("timeout") or (180 if style == "ollama" else 90)),
            "custom": False,
        }
    for item in cfg.get("custom", []) or []:
        if str(item.get("id", "")) == name:
            return {
                "id": name,
                "label": str(item.get("name") or name),
                "style": str(item.get("style") or "openai"),
                "base_url": str(item.get("base_url") or "").rstrip("/"),
                "model": str(item.get("model") or ""),
                "api_key": str(item.get("api_key") or ""),
                "timeout": int(item.get("timeout") or 90),
                "custom": True,
            }
    return None


def provider_status() -> dict[str, Any]:
    cfg = load_config()
    name = cfg.get("provider", "none")
    p = resolve_provider(cfg)
    if p is None:
        active = "none (motor desconocido)" if name != "none" else "none"
    elif p["style"] in ("openai", "anthropic") and not p["api_key"] and p["id"] != "ollama":
        active = f"{p['label']} (falta API key)"
    elif p["style"] == "ollama":
        active = f"{p['label']} ({p['model']})"
    else:
        active = p["label"]
    return {
        "configured": name,
        "active": active,
        "has_key": bool(p and p["api_key"]),
        "config_path": str(CONFIG_PATH),
        "custom": cfg.get("custom", []),
    }


def add_custom_engine(values: dict[str, Any]) -> tuple[bool, str]:
    """Agrega un motor personalizado compatible con alguna de las tres APIs soportadas."""
    cfg = load_config()
    raw_id = re.sub(r"[^a-z0-9_-]+", "-", str(values.get("id", "")).lower()).strip("-")
    name = str(values.get("name", "")).strip()
    style = str(values.get("style", "openai")).strip()
    url = str(values.get("base_url", "")).strip().rstrip("/")
    model = str(values.get("model", "")).strip()
    if not url:
        return False, "Falta la URL base (por ejemplo https://api.groq.com/openai/v1)."
    if not model:
        return False, "Falta el nombre del modelo."
    if style not in {"openai", "anthropic", "ollama"}:
        return False, "El estilo debe ser openai, anthropic u ollama."
    item_id = raw_id or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"custom-{len(cfg['custom']) + 1}"
    ids = [str(x.get("id", "")) for x in cfg["custom"]] + list(BUILTIN_DEFAULTS)
    if item_id in ids:
        return False, f"Ya existe un motor con el identificador '{item_id}'."
    cfg["custom"].append({
        "id": item_id,
        "name": name or item_id,
        "style": style,
        "base_url": url,
        "api_key": str(values.get("api_key", "")),
        "model": model,
    })
    save_config(cfg)
    return True, f"Motor '{name or item_id}' agregado con el id '{item_id}'."


def remove_custom_engine(item_id: str) -> None:
    cfg = load_config()
    cfg["custom"] = [x for x in cfg.get("custom", []) if str(x.get("id", "")) != item_id]
    if cfg.get("provider") == item_id:
        cfg["provider"] = "none"
    save_config(cfg)


def connect_engine(values: dict[str, Any]) -> tuple[bool, str]:
    """Guarda los datos de un motor (integrado o personalizado) y lo activa.

    Si el motor ya existe se actualiza, así que el asistente «Conectar» se puede
    volver a usar para cambiar la key o el modelo sin duplicar entradas.
    """
    cfg = load_config()
    item_id = re.sub(r"[^a-z0-9_-]+", "-", str(values.get("id", "")).lower()).strip("-")
    name = str(values.get("name") or item_id).strip()
    style = str(values.get("style") or "openai").strip()
    base_url = str(values.get("base_url") or "").strip().rstrip("/")
    model = str(values.get("model") or "").strip()
    key = str(values.get("api_key") or "").strip()
    if not base_url or not model:
        return False, "Faltan la URL base o el modelo."
    if style not in {"openai", "anthropic", "ollama"}:
        return False, "El estilo debe ser openai, anthropic u ollama."
    if not item_id:
        return False, "Falta el identificador del motor."

    if item_id in BUILTIN_DEFAULTS:
        section = cfg.setdefault(item_id, {})
        section["api_key"] = key or str(section.get("api_key", ""))
        section["model"] = model
        section["base_url"] = base_url
    else:
        entry = {
            "id": item_id, "name": name, "style": style,
            "base_url": base_url, "model": model, "api_key": key,
        }
        for i, existing in enumerate(cfg.get("custom", [])):
            if str(existing.get("id", "")) == item_id:
                entry["api_key"] = key or str(existing.get("api_key", ""))
                cfg["custom"][i] = entry
                break
        else:
            cfg["custom"].append(entry)
    cfg["provider"] = item_id
    save_config(cfg)
    return True, f"'{name}' conectado y activado."


def disconnect_engine(item_id: str) -> None:
    """Quita un motor: borra el personalizado o limpia la config del integrado."""
    cfg = load_config()
    if item_id in BUILTIN_DEFAULTS:
        style, url, model = BUILTIN_DEFAULTS[item_id]
        cfg[item_id] = {"api_key": "", "model": model, "base_url": url}
    else:
        cfg["custom"] = [x for x in cfg.get("custom", []) if str(x.get("id", "")) != item_id]
    if cfg.get("provider") == item_id:
        cfg["provider"] = "none"
    save_config(cfg)


def activate_engine(item_id: str) -> bool:
    """Activa un motor ya configurado sin tocar sus datos."""
    cfg = load_config()
    if item_id in BUILTIN_DEFAULTS:
        cfg.setdefault(item_id, {})
    elif not any(str(x.get("id", "")) == item_id for x in cfg.get("custom", [])):
        return False
    cfg["provider"] = item_id
    save_config(cfg)
    return True


def disable_ai() -> None:
    """Vuelve al modo reglas sin borrar los motores configurados."""
    cfg = load_config()
    cfg["provider"] = "none"
    save_config(cfg)


def connect_options() -> list[dict[str, Any]]:
    """Opciones del formulario único de Conectar, con los valores actuales."""
    cfg = load_config()
    out: list[dict[str, Any]] = []
    for entry in PROVIDER_CATALOG:
        item = dict(entry)
        if entry["builtin"]:
            section = cfg.get(entry["id"], {}) or {}
            item["base_url"] = section.get("base_url") or entry["base_url"]
            item["model"] = section.get("model") or entry["model"]
            item["has_key"] = bool(section.get("api_key"))
        else:
            found = next((x for x in cfg.get("custom", []) if str(x.get("id", "")) == entry["id"]), None)
            if found:
                item["name"] = found.get("name") or entry["name"]
                item["base_url"] = found.get("base_url") or entry["base_url"]
                item["model"] = found.get("model") or entry["model"]
                item["style"] = found.get("style") or entry["style"]
                item["has_key"] = bool(found.get("api_key"))
        out.append(item)
    known = {x["id"] for x in out}
    for extra in cfg.get("custom", []):
        eid = str(extra.get("id", ""))
        if eid in known:
            continue
        out.append({
            "id": eid, "name": str(extra.get("name") or eid), "builtin": False,
            "style": str(extra.get("style", "openai")),
            "base_url": str(extra.get("base_url", "")), "model": str(extra.get("model", "")),
            "key_url": "", "docs_url": "",
            "needs_key": str(extra.get("style", "openai")) != "ollama",
            "has_key": bool(extra.get("api_key")),
        })
    return out


def configured_engines() -> list[dict[str, Any]]:
    """Motores dados de alta, para mostrarlos con opción de desconectar."""
    cfg = load_config()
    out: list[dict[str, Any]] = []
    for entry in PROVIDER_CATALOG:
        pid = entry["id"]
        if entry["builtin"]:
            section = cfg.get(pid, {}) or {}
            has_key = bool(section.get("api_key"))
            configured = has_key or pid == "ollama"
        else:
            found = next((x for x in cfg.get("custom", []) if str(x.get("id", "")) == pid), None)
            if not found:
                continue
            has_key = bool(found.get("api_key"))
            configured = True
        out.append({**entry, "has_key": has_key, "configured": configured,
                    "active": cfg.get("provider") == pid})
    for extra in cfg.get("custom", []):
        if any(e["id"] == str(extra.get("id", "")) for e in out):
            continue
        out.append({
            "id": str(extra.get("id", "")), "name": str(extra.get("name") or extra.get("id")),
            "builtin": False, "style": str(extra.get("style", "openai")),
            "key_url": "", "docs_url": "",
            "base_url": str(extra.get("base_url", "")), "model": str(extra.get("model", "")),
            "needs_key": extra.get("style", "openai") != "ollama",
            "has_key": bool(extra.get("api_key")), "configured": True,
            "active": cfg.get("provider") == str(extra.get("id", "")),
        })
    return out


def list_models(provider_id: str = "", base_url: str = "", api_key: str = "") -> dict[str, Any]:
    """Consulta los modelos disponibles usando la credencial del proveedor.

    - OpenAI-compatible: GET {base_url}/models
    - Anthropic: GET {base_url}/models con x-api-key
    - Ollama: GET {base_url}/api/tags
    """
    cfg = load_config()
    pid = str(provider_id or cfg.get("provider", "none"))
    p = None
    if pid in BUILTIN_DEFAULTS or any(str(x.get("id", "")) == pid for x in cfg.get("custom", [])):
        p = resolve_provider({"provider": pid, **{k: cfg.get(k, {}) for k in BUILTIN_DEFAULTS}, "custom": cfg.get("custom", [])})
    if p is None:
        return {"ok": False, "modelos": [], "error": "Motor no encontrado"}

    url = str(base_url or p["base_url"]).strip().rstrip("/")
    key = str(api_key if api_key else p["api_key"]).strip()
    try:
        if p["style"] == "ollama":
            resp = requests.get(url + "/api/tags", timeout=30)
            resp.raise_for_status()
            nombres = [m.get("name", "") for m in resp.json().get("models", [])]
        else:
            headers = {"Content-Type": "application/json"}
            if key:
                if p["style"] == "anthropic":
                    headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
                else:
                    headers["Authorization"] = f"Bearer {key}"
            resp = requests.get(url + "/models", headers=headers, timeout=30)
            resp.raise_for_status()
            nombres = [m.get("id", "") for m in resp.json().get("data", [])]
        modelos = sorted({n.removeprefix("models/") for n in nombres if n})
        return {"ok": True, "modelos": modelos[:80], "error": ""}
    except Exception as exc:
        return {"ok": False, "modelos": [], "error": str(exc)}


def test_provider() -> dict[str, Any]:
    """Prueba rápida del motor activo; nunca modifica datos del perfil."""
    try:
        result = _chat_json(
            "Responde únicamente con un objeto JSON válido.",
            'Devuelve exactamente {"ok": true, "saludo": "hola"}.',
        )
        if not isinstance(result, dict) or "ok" not in result:
            raise ValueError("El motor respondió pero no con el JSON esperado")
        return {"ok": True, "mensaje": "Conexión correcta. El motor responde en JSON."}
    except Exception as exc:
        return {"ok": False, "mensaje": f"No se pudo conectar: {exc}"}


# ------------------------------------------------------------ proveedores ----

SYSTEM_GROUNDING = (
    "Eres un asistente de currículums. REGLA ABSOLUTA: no inventes, no exageres y no "
    "añadas datos que no estén literalmente en la información del candidato. Solo puedes "
    "reordenar, destacar y redactar de forma más clara lo que el candidato ya escribió. "
    "Devuelve SIEMPRE un objeto JSON válido, sin texto adicional ni markdown."
)


def _chat_json(system: str, user: str) -> dict[str, Any]:
    """Llama al motor configurado y devuelve un dict JSON.

    Soporta tres estilos de API: OpenAI-compatible, Anthropic y Ollama. Cualquier
    motor personalizado se mapea a uno de estos estilos desde la configuración.
    """
    p = resolve_provider()
    if p is None or p["id"] == "none":
        raise RuntimeError("Sin proveedor de IA configurado")
    if not p["base_url"]:
        raise RuntimeError("Falta la URL base del motor de IA")
    if not p["model"]:
        raise RuntimeError("Falta el nombre del modelo")
    base, style = p["base_url"], p["style"]
    timeout = p["timeout"]

    if style == "openai":
        payload: dict[str, Any] = {
            "model": p["model"],
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        # Los motores personalizados no siempre soportan response_format; el prompt
        # ya pide JSON explícitamente, así que solo lo enviamos al proveedor nativo.
        if p["id"] == "openai":
            payload["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if p["api_key"]:
            headers["Authorization"] = f"Bearer {p['api_key']}"
        resp = requests.post(base + "/chat/completions", headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()["choices"][0]["message"]["content"]
    elif style == "anthropic":
        headers = {
            "x-api-key": p["api_key"] or "sin-key",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        resp = requests.post(base + "/messages", headers=headers, json={
            "model": p["model"],
            "max_tokens": 4096,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()["content"][0]["text"]
    elif style == "ollama":
        resp = requests.post(base + "/api/chat", json={
            "model": p["model"],
            "format": "json",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
        }, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()["message"]["content"]
    else:
        raise RuntimeError(f"Estilo de API no soportado: {style}")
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


# -------------------------------------------------------------- parse CV ----

CV_PARSE_SYSTEM = SYSTEM_GROUNDING + (
    " Extrae los datos de un currículum. Devuelve exactamente este JSON: "
    "{\"profile\":{\"nombre\":\"\",\"email\":\"\",\"telefono\":\"\",\"ubicacion\":\"\","
    "\"linkedin\":\"\",\"github\":\"\",\"web\":\"\",\"titulo\":\"\",\"resumen\":\"\"},"
    "\"experiencias\":[{\"cargo\":\"\",\"empresa\":\"\",\"ubicacion\":\"\",\"modalidad\":\"\","
    "\"fecha_inicio\":\"\",\"fecha_fin\":\"\",\"actual\":false,\"logros\":[],\"skills\":[],\"descripcion\":\"\"}],"
    "\"proyectos\":[{\"nombre\":\"\",\"descripcion\":\"\",\"url\":\"\",\"fecha_inicio\":\"\",\"fecha_fin\":\"\","
    "\"logros\":[],\"skills\":[],\"destacado\":false}],"
    "\"educacion\":[{\"titulo\":\"\",\"institucion\":\"\",\"fecha_inicio\":\"\",\"fecha_fin\":\"\",\"descripcion\":\"\"}],"
    "\"idiomas\":[{\"nombre\":\"\",\"nivel\":\"\",\"descripcion\":\"\"}],"
    "\"certificaciones\":[{\"nombre\":\"\",\"emisor\":\"\",\"fecha\":\"\",\"url\":\"\"}],"
    "\"skills\":[{\"nombre\":\"\",\"categoria\":\"\",\"nivel\":\"\"}]}. "
    "Cada logro va en un elemento separado, con el texto literal del CV. "
    "Separa cargo, empresa, modalidad y país aunque estén en la misma línea. "
    "Incluye los proyectos personales en 'proyectos' (no los mezcles con 'experiencias'); "
    "si el CV no trae proyectos, devuelve 'proyectos': []. "
    "No resumas, no agrupes cargos distintos y no inventes datos: si algo no aparece, deja el campo vacío."
)


def extract_cv(text: str) -> dict[str, Any]:
    """Estructura el texto de un CV usando el motor de IA configurado."""
    return _chat_json(CV_PARSE_SYSTEM, (text or "")[:30000])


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


def analyze_match(
    profile: dict[str, Any],
    experiencias: list[dict[str, Any]],
    job: dict[str, Any],
    skills: list[dict[str, Any]] | None = None,
    proyectos: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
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
                "proyectos": [
                    {"nombre": p.get("nombre", ""), "logros": p.get("logros", []), "skills": p.get("skills", [])}
                    for p in (proyectos or [])
                ],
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
        return _rule_analyze(profile, experiencias, job, skills or [], proyectos or [])


def _rule_analyze(profile, experiencias, job, skills, proyectos=None) -> dict[str, Any]:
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
    for p in (proyectos or []):
        profile_parts.append(p.get("nombre", ""))
        profile_parts.extend(p.get("logros", []) or [])
        profile_parts.extend(p.get("skills", []) or [])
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


# --------------------------------------------- descubrir marcadores ----

QUESTIONS_SYSTEM = SYSTEM_GROUNDING + (
    " Genera preguntas de entrevista para descubrir experiencia que el CV no muestra. "
    "Devuelve exactamente {\"preguntas\":[\"...\"]} con 6 a 8 preguntas en español, "
    "concretas y abiertas. Basate en los datos del perfil, en los requisitos que faltan "
    "de la oferta y en el foco indicado. "
    "Si el foco es una experiencia laboral, indaga funciones concretas que hacía, "
    "herramientas y tecnologías que utilizó, procedimientos y formas de trabajo, "
    "resultados/alcance y decisiones que tomó. "
    "Si el foco es un proyecto personal, indaga objetivo, tecnologías, decisiones y resultados. "
    "Si el foco es general, invita a compartir experiencia adicional (cursos, voluntariado, "
    "herramientas, logros o responsabilidades que no estén en el CV). "
    "Si es una oferta, prepara preguntas de entrevista para que el candidato cuente ejemplos "
    "concretos de su experiencia relacionados con los requisitos. No pidas inventar nada."
)


def generate_questions(
    profile: dict[str, Any],
    experiencias: list[dict[str, Any]],
    skills: list[dict[str, Any]],
    job: dict[str, Any] | None = None,
    faltantes: list[str] | None = None,
    foco: dict[str, Any] | None = None,
) -> list[str]:
    job = job or {}
    foco = foco or {}
    payload = {
        "titulo": profile.get("titulo", ""),
        "resumen": profile.get("resumen", ""),
        "cargos": [e.get("cargo", "") for e in experiencias],
        "habilidades": [s.get("nombre", "") for s in skills],
        "oferta": {"titulo": job.get("titulo", ""), "requisitos": job.get("requisitos", []) or []},
        "faltantes_en_perfil": faltantes or [],
        "foco": foco,
        "experiencias": [
            {
                "id": e.get("id"), "cargo": e.get("cargo", ""), "empresa": e.get("empresa", ""),
                "descripcion": e.get("descripcion", ""), "logros": e.get("logros", []) or [],
                "skills": e.get("skills", []) or [],
            } for e in experiencias[:6]
        ],
    }
    if foco:
        try:
            result = _chat_json(QUESTIONS_SYSTEM, json.dumps(payload, ensure_ascii=False))
            preguntas = [str(x).strip() for x in result.get("preguntas", []) if str(x).strip()]
            if len(preguntas) >= 3:
                return preguntas[:8]
        except Exception:
            pass
        tipo = str(foco.get("tipo", ""))
        nombre = foco.get("nombre") or foco.get("cargo") or "ese trabajo"
        if tipo == "general":
            return [
                "¿Hay cursos, certificaciones o formación que no estén en tu CV y que quieras destacar?",
                "¿Has hecho trabajo voluntario, freelance, docencia o mentoring? Cuéntalo brevemente.",
                "¿Qué herramientas, tecnologías o procedimientos conoces que no aparezcan todavía en tu perfil?",
                "¿Hay algún logro o responsabilidad que no hayas incluido en tu CV por parecer secundario?",
                "¿Qué tipo de tareas o proyectos disfrutas más y en cuáles tienes más experiencia?",
                "¿Hay algo más sobre tu disponibilidad, idiomas o forma de trabajar que quieras compartir?",
            ]
        out_foco = [
            f"¿Qué funciones o tareas concretas hacías en {nombre}? Describe un día típico o una tarea puntual.",
            f"¿Qué herramientas y tecnologías utilizaste en {nombre}? Menciona cuáles y para qué.",
            f"¿Qué procedimientos, metodologías o formas de trabajo seguiste en {nombre}?",
            f"¿Qué resultado medible o mejora concreta lograste en {nombre} y cómo lo conseguiste?",
            f"¿Qué decisiones técnicas o de proceso tomaste en {nombre} y por qué?",
            f"¿Con quién colaboraste en {nombre} y qué alcance tenía lo que hacías?",
            f"¿Resolviste algún problema o incidencia en {nombre}? Cuenta qué pasó y qué hiciste.",
            f"¿Hay algo de {nombre} que no hayas puesto en el CV y que pueda sumar?",
        ]
        if foco.get("descripcion"):
            out_foco.insert(1, f"En {nombre} describiste: «{str(foco['descripcion'])[:180]}». ¿Qué funciones, herramientas o logro concreto puedes añadir?")
        return out_foco[:8]
    try:
        result = _chat_json(QUESTIONS_SYSTEM, json.dumps(payload, ensure_ascii=False))
        preguntas = [str(x).strip() for x in result.get("preguntas", []) if str(x).strip()]
        if len(preguntas) >= 3:
            return preguntas[:8]
    except Exception:
        pass
    # Respaldo: preguntas genéricas pero concretas.
    out: list[str] = []
    for falta in (faltantes or [])[:4]:
        out.append(f"¿Has trabajado con {falta}? Cuéntame un proyecto concreto y qué hiciste tú.")
    for e in experiencias[:2]:
        out.append(f"En tu puesto de {e.get('cargo', '')}, ¿qué resultado medible lograste y cómo lo conseguiste?")
    out.append("¿Hay logros o proyectos que hayas dejado fuera del CV por parecer secundarios?")
    out.append("¿Qué decisiones técnicas tomaste y por qué?")
    return out[:8]


MARKERS_SYSTEM = SYSTEM_GROUNDING + (
    " Extrae marcadores literales de las respuestas del candidato. Devuelve exactamente: "
    "{\"marcadores\":[{\"texto\":\"...\",\"tipo\":\"logro\",\"cargo_id\":0,\"proyecto_id\":0,\"evidencia\":\"...\"}]}. "
    "tipo debe ser 'logro' (función, procedimiento, responsabilidad o resultado concreto) "
    "o 'skill' (tecnología, herramienta, metodología o competencia). "
    "texto = el dato concreto, copiado literalmente de la respuesta. "
    "evidencia = la frase exacta de la respuesta de la que sale. "
    "cargo_id = el id del cargo relacionado, o 0. proyecto_id = el id del proyecto relacionado, o 0. "
    "Prioriza funciones, herramientas, tecnologías, procedimientos y logros que puedas "
    "convertir en viñetas o habilidades del CV. No inventes, resumas ni parafrasees."
)

_MARKER_VERBS = (
    "implement", "optimiz", "reduj", "lider", "cre", "diseñ", "desarroll", "migr",
    "automatiz", "mejor", "ahorr", "integr", "constru", "gestion", "coord", "escal",
    "refactor", "document", "analiz", "resolv", "diseñ", "lanc", "logr", "aument",
)


def _rule_markers(
    answers: list[dict[str, Any]],
    cargos: list[dict[str, Any]],
    proyectos: list[dict[str, Any]],
    experiencia_id: int = 0,
    proyecto_id: int = 0,
) -> list[dict[str, Any]]:
    """Respaldo sin IA: solo copia literales de la respuesta, sin interpretar."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ans in answers:
        texto_resp = str(ans.get("respuesta", ""))
        if not texto_resp.strip():
            continue
        lower = texto_resp.casefold()
        # Habilidades del vocabulario que aparecen literalmente.
        for skill in SKILL_VOCAB:
            if skill.casefold() in lower and skill.casefold() not in seen:
                for frag in re.split(r"[\n.;]+", texto_resp):
                    if skill.casefold() in frag.casefold():
                        ev = frag.strip(" -•*\t")
                        if ev and skill.casefold() in ev.casefold():
                            seen.add(skill.casefold())
                            out.append({
                                "texto": skill, "evidencia": ev, "tipo": "skill",
                                "cargo_id": experiencia_id, "proyecto_id": proyecto_id,
                            })
                        break
        # Frases con acción o cifra como posibles logros.
        for frag in re.split(r"[\n.;]+", texto_resp):
            ev = frag.strip(" -•*\t")
            if len(ev) < 15 or len(ev) > 260:
                continue
            low = ev.casefold()
            if re.search(r"\d", ev) or any(v in low for v in _MARKER_VERBS):
                key = ev.casefold()
                if key not in seen:
                    seen.add(key)
                    out.append({
                        "texto": ev, "evidencia": ev, "tipo": "logro",
                        "cargo_id": experiencia_id, "proyecto_id": proyecto_id,
                    })
            if len(out) >= 25:
                return out
    return out


def extract_markers(
    answers: list[dict[str, Any]],
    cargos: list[dict[str, Any]],
    proyectos: list[dict[str, Any]] | None = None,
    experiencia_id: int = 0,
    proyecto_id: int = 0,
) -> list[dict[str, Any]]:
    proyectos = proyectos or []
    try:
        result = _chat_json(MARKERS_SYSTEM, json.dumps({
            "cargos": [{"id": c.get("id"), "cargo": c.get("cargo", "")} for c in cargos],
            "proyectos": [{"id": p.get("id"), "nombre": p.get("nombre", "")} for p in proyectos],
            "foco": {"experiencia_id": experiencia_id, "proyecto_id": proyecto_id},
            "respuestas": answers,
        }, ensure_ascii=False))
        out: list[dict[str, Any]] = []
        for item in result.get("marcadores", []) or []:
            if not isinstance(item, dict):
                continue
            texto = str(item.get("texto", "")).strip()
            evidencia = str(item.get("evidencia", "")).strip()
            if not texto or not evidencia:
                continue
            cargo_id = item.get("cargo_id", 0)
            proy_id = item.get("proyecto_id", 0)
            out.append({
                "texto": texto, "evidencia": evidencia,
                "tipo": "skill" if str(item.get("tipo", "")).lower() in ("skill", "skills", "habilidad") else "logro",
                "cargo_id": experiencia_id or (int(cargo_id) if str(cargo_id).isdigit() else 0),
                "proyecto_id": proyecto_id or (int(proy_id) if str(proy_id).isdigit() else 0),
            })
        if out:
            return out
    except Exception:
        pass
    return _rule_markers(answers, cargos, proyectos, experiencia_id, proyecto_id)


# ---------------------------------------------------- adaptar el CV ----

TAILOR_SYSTEM = SYSTEM_GROUNDING + (
    " Adapta un CV a una oferta. Devuelve exactamente este JSON: "
    "{\"resumen\":\"\",\"experiencias\":[{\"id\":0,\"logros\":[\"...\"]}],\"skills\":[\"...\"]}. "
    "resumen = una frase del resumen original del perfil, copiada literalmente (puedes recortar, no añadir). "
    "experiencias = para cada id de cargo, sus logros REORDENADOS por relevancia a la oferta; "
    "copia cada logro EXACTAMENTE como está, sin cambiar ni una palabra. "
    "skills = nombres de habilidades del perfil ordenados por relevancia, copiados exactamente. "
    "No elimines logros con información importante. No inventes ni reescribas nada."
)


def tailor_cv(
    profile: dict[str, Any],
    experiencias: list[dict[str, Any]],
    skills: list[dict[str, Any]],
    job: dict[str, Any],
) -> dict[str, Any] | None:
    """Propone orden y resumen para el CV. El llamador valida que todo sea literal."""
    try:
        payload = {
            "resumen_original": profile.get("resumen", ""),
            "experiencias": [
                {"id": e.get("id"), "cargo": e.get("cargo", ""), "logros": e.get("logros", []) or []}
                for e in experiencias
            ],
            "skills": [s.get("nombre", "") for s in skills],
            "oferta": {
                "titulo": job.get("titulo", ""),
                "requisitos": job.get("requisitos", []) or [],
                "detalle": job.get("detalle", ""),
            },
        }
        result = _chat_json(TAILOR_SYSTEM, json.dumps(payload, ensure_ascii=False))
        if not isinstance(result, dict):
            return None
        result.setdefault("resumen", "")
        result.setdefault("experiencias", [])
        result.setdefault("skills", [])
        return result
    except Exception:
        return None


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
