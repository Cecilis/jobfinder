"""Importación de CVs existentes (txt / docx / pdf) a datos editables.

Dos caminos:
- Con un motor de IA activo, el texto se estructura con el modelo (sin inventar).
- Sin IA (o si falla), un parser heurístico local reconoce secciones, cargos,
  fechas mes/año, logros y habilidades.

En ambos casos el resultado se muestra como vista previa y el usuario lo afina.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import ai
from .ai import LANG_NAMES, SKILL_VOCAB

SECTION_HEADERS = {
    "experiencia": ["experiencia", "experiencia laboral", "experiencia profesional", "work experience", "employment", "career"],
    "proyectos": [
        "proyectos", "proyectos personales", "proyectos técnicos", "proyectos tecnicos",
        "projects", "personal projects", "technical projects", "side projects", "portafolio", "portfolio",
    ],
    "educacion": ["educación", "educacion", "formación", "formacion", "education", "academic"],
    "skills": ["habilidades", "competencias", "skills", "technical skills", "tecnologías", "tecnologias"],
    "idiomas": ["idiomas", "languages", "idioma"],
    "certificacion": ["certificaciones", "certificados", "certifications", "cursos"],
    "resumen": ["resumen", "perfil", "about me", "summary", "profile"],
}

MONTHS = (
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|"
    "ene|feb|mar|abr|may|jun|jul|ago|sep|sept|oct|nov|dic|"
    "january|february|march|april|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec"
)
DATE_TOKEN = (
    r"(?:\d{1,2}[/\-.]\d{4}|\d{4}[/\-.]\d{1,2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|"
    rf"\b(?:{MONTHS})\s+\d{{4}}|\b(?:19|20)\d{{2}}\b)"
)
DATE_RE = re.compile(DATE_TOKEN, re.IGNORECASE)
DATE_LINE_RE = re.compile(
    rf"^\s*{DATE_TOKEN}(?:\s*[-–—a]\s*(?:{DATE_TOKEN}|presente|actual|hoy|now|current))?\s*\.?\s*$",
    re.IGNORECASE,
)

PROFILE_FIELDS = ("nombre", "email", "telefono", "ubicacion", "linkedin", "github", "web", "titulo", "resumen")


# ---------------------------------------------------------------- lectura ----

def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md", ".text"):
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".docx":
        from docx import Document

        doc = Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    if suffix == ".pdf":
        try:
            import pdfplumber

            with pdfplumber.open(str(path)) as pdf:
                return "\n".join(page.extract_text() or "" for page in pdf.pages)
        except Exception as exc:  # pragma: no cover - depende de la librería instalada
            raise RuntimeError(f"No se pudo leer el PDF: {exc}") from exc
    raise RuntimeError(f"Formato no soportado: {suffix}. Usa .txt, .docx o .pdf")


# -------------------------------------------------------------------- IA ----

def parse_cv_ai(text: str) -> dict[str, Any]:
    """Estructura el CV con el motor configurado y normaliza la respuesta."""
    raw = ai.extract_cv(text)

    def as_list(value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            return [value]
        return []

    def as_str(value: Any) -> str:
        return "" if value is None else str(value).strip()

    def normalize(items: Any, fields: tuple[str, ...], lists: tuple[str, ...] = ()) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in as_list(items):
            if not isinstance(item, dict):
                continue
            row: dict[str, Any] = {f: as_str(item.get(f, "")) for f in fields}
            for key in lists:
                row[key] = [as_str(x) for x in as_list(item.get(key, [])) if as_str(x)]
            if "actual" in item:
                row["actual"] = 1 if item["actual"] in (True, 1, "1", "true", "True", "sí", "si") else 0
            if "destacado" in item:
                row["destacado"] = 1 if item["destacado"] in (True, 1, "1", "true", "True", "sí", "si") else 0
            out.append(row)
        for i, row in enumerate(out):
            row["orden"] = i
        return out

    profile_raw = raw.get("profile") or {}
    profile = {f: as_str(profile_raw.get(f, "")) for f in PROFILE_FIELDS}
    return {
        "profile": profile,
        "experiencias": normalize(
            raw.get("experiencias"),
            ("cargo", "empresa", "ubicacion", "modalidad", "fecha_inicio", "fecha_fin", "descripcion"),
            ("logros", "skills"),
        ),
        "proyectos": normalize(
            raw.get("proyectos") or raw.get("proyecto"),
            ("nombre", "descripcion", "url", "fecha_inicio", "fecha_fin"),
            ("logros", "skills"),
        ),
        "educacion": normalize(raw.get("educacion"), ("titulo", "institucion", "fecha_inicio", "fecha_fin", "descripcion")),
        "idiomas": normalize(raw.get("idiomas"), ("nombre", "nivel", "descripcion")),
        "certificaciones": normalize(raw.get("certificacion") or raw.get("certificaciones"), ("nombre", "emisor", "fecha", "url")),
        "skills": normalize(raw.get("skills"), ("nombre", "categoria", "nivel")),
        "sections_encontradas": [k for k in raw if k != "texto"],
        "texto": text,
        "metodo": "IA",
    }


# ------------------------------------------------------------- respaldo ----

def parse_cv(text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln]
    result: dict[str, Any] = {
        "profile": {}, "experiencias": [], "proyectos": [], "educacion": [], "idiomas": [],
        "certificaciones": [], "skills": [], "texto": text, "metodo": "reglas",
    }

    joined = "\n".join(non_empty)
    profile = result["profile"]
    m = re.search(r"[\w.+-]+@[\w.-]+\.\w+", joined)
    if m:
        profile["email"] = m.group(0)
    m = re.search(r"(?:\+?\d[\d\s().-]{7,}\d)", joined)
    if m and len(re.sub(r"\D", "", m.group(0))) >= 9:
        profile["telefono"] = m.group(0).strip()
    for key, pattern in [
        ("linkedin", r"(?:https?://)?(?:www\.)?linkedin\.com/\S+"),
        ("github", r"(?:https?://)?(?:www\.)?github\.com/\S+"),
    ]:
        m = re.search(pattern, joined, re.IGNORECASE)
        if m:
            profile[key] = m.group(0).rstrip(".,)")
    if non_empty:
        candidate = non_empty[0]
        if "@" not in candidate and len(candidate) < 80 and not DATE_RE.search(candidate):
            profile["nombre"] = candidate
        for second in non_empty[1:4]:
            if "@" in second or DATE_RE.search(second):
                continue
            if "|" in second and len(second) < 100:
                profile["titulo"] = second.split("|")[0].strip()
                break

    sections: dict[str, list[str]] = {}
    current = "header"
    for ln in lines:
        key = _match_header(ln)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(ln)
    result["sections_encontradas"] = [k for k in sections if k != "header"]

    if "resumen" in sections:
        profile["resumen"] = " ".join(x.strip() for x in sections["resumen"] if x.strip())[:1200]
    if "experiencia" in sections:
        result["experiencias"] = _split_experience(sections["experiencia"])
    if "proyectos" in sections:
        result["proyectos"] = _split_projects(sections["proyectos"])
    if "educacion" in sections:
        result["educacion"] = _split_simple(sections["educacion"], "titulo", "institucion")
    if "idiomas" in sections:
        for key, value in LANG_NAMES.items():
            for ln in sections["idiomas"]:
                if key in ln.lower():
                    result["idiomas"].append({"nombre": value, "nivel": ln.strip(), "descripcion": ""})
                    break
        result["idiomas"] = list({d["nombre"]: d for d in result["idiomas"]}.values())
    if "certificacion" in sections:
        for ln in sections["certificacion"]:
            clean = ln.strip(" •-*–\t")
            if 3 < len(clean) < 160:
                result["certificaciones"].append({"nombre": clean, "emisor": "", "fecha": "", "url": ""})

    skills_text = "\n".join(sections.get("skills", []))
    found = [s for s in SKILL_VOCAB if s in skills_text.lower()]
    if not found:
        found = [s.strip(" •-*–") for s in sections.get("skills", []) if s.strip()][:25]
    for exp in result["experiencias"]:
        found.extend(exp.get("skills", []))
    for proj in result.get("proyectos", []):
        found.extend(proj.get("skills", []))
    result["skills"] = [
        {"nombre": s, "categoria": "", "nivel": ""}
        for s in _dedupe(found) if s.lower() != "ia"
    ][:40]
    for i, exp in enumerate(result["experiencias"]):
        exp["skills"] = _dedupe(exp.get("skills", []))[:25]
        exp["orden"] = i
    for i, proj in enumerate(result.get("proyectos", [])):
        proj["skills"] = _dedupe(proj.get("skills", []))[:25]
        proj["orden"] = i
    return result


def _match_header(line: str) -> str | None:
    raw = line.strip()
    if not raw or len(raw) > 45:
        return None
    # Una línea tipo «Tecnologías: Python, SQL» es contenido, no un encabezado.
    if ":" in raw.rstrip(":"):
        return None
    clean = raw.strip(":").strip().lower()
    if not clean:
        return None
    for key, variants in SECTION_HEADERS.items():
        if any(clean == v or clean.startswith(v) for v in variants):
            return key
    return None


def _is_date_line(line: str) -> bool:
    if not line or line.lstrip().startswith(("•", "o ", "- ")):
        return False
    if "|" in line or "—" in line:
        return False
    return bool(DATE_LINE_RE.match(line)) or (bool(DATE_RE.search(line)) and len(line) <= 45)


def _is_entry_header(line: str) -> bool:
    if not line or line.lstrip().startswith(("•", "o ")):
        return False
    if _is_date_line(line) or len(line) > 160:
        return False
    return "|" in line or "—" in line


def _normalize_modalidad(value: str) -> str:
    v = value.lower()
    if "hibrid" in v or "hybrid" in v:
        return "Híbrido"
    if "remot" in v or "teletrabajo" in v or "remote" in v:
        return "Remoto"
    if "presencial" in v or "en sitio" in v or "onsite" in v or "oficina" in v:
        return "En sitio"
    return value.strip()


def _entry_info(line: str) -> dict[str, Any]:
    left, sep, right = line.partition("—")
    if not sep:
        left, sep, right = line.partition(" – ")
    if not sep:
        left, sep, right = line.partition(" - ")
    parts = [p.strip() for p in left.split("|") if p.strip()]
    cargo = DATE_RE.sub("", parts[0] if parts else "").strip(" -–|\t")
    empresa = DATE_RE.sub("", " | ".join(parts[1:])).strip(" -–|\t")
    modalidad = ""
    ubicacion = ""
    if right.strip():
        pieces = [p.strip() for p in right.split(",") if p.strip()]
        first = pieces[0] if pieces else ""
        if re.search(r"remot|hibrid|presencial|en sitio|onsite|oficina|teletrabajo", first, re.IGNORECASE):
            modalidad = _normalize_modalidad(first)
            ubicacion = ", ".join(pieces[1:])
        else:
            ubicacion = ", ".join(pieces)
    return {
        "cargo": cargo[:120], "empresa": empresa[:120],
        "ubicacion": ubicacion[:120], "modalidad": modalidad,
        "fecha_inicio": "", "fecha_fin": "", "actual": 0,
        "descripcion": "", "logros": [], "skills": [],
    }


def _split_dates(text: str) -> tuple[str, str, int]:
    tokens = DATE_RE.findall(text)
    actual = 1 if re.search(r"presente|actual|hoy|now|current", text, re.IGNORECASE) else 0
    if not tokens:
        return "", "", actual
    inicio = tokens[0]
    fin = tokens[1] if len(tokens) > 1 else ""
    return inicio, "" if actual else fin, actual


def _split_experience(lines: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if _is_entry_header(line):
            if current:
                out.append(current)
            current = _entry_info(line)
            continue
        if _is_date_line(line):
            if current is None:
                continue
            inicio, fin, actual = _split_dates(line)
            current["fecha_inicio"] = inicio
            current["fecha_fin"] = fin
            current["actual"] = actual
            continue
        if current is None:
            current = {
                "cargo": line[:120], "empresa": "", "ubicacion": "", "modalidad": "",
                "fecha_inicio": "", "fecha_fin": "", "actual": 0,
                "descripcion": "", "logros": [], "skills": [],
            }
            continue
        bullet = re.match(r"^[•o]\s*(.*)$", line)
        if bullet:
            content = bullet.group(1).strip()
            low = content.lower()
            if low.startswith("logros"):
                continue
            if re.match(r"^tecnolog", low):
                tail = content.split(":", 1)[-1]
                current["skills"].extend(
                    s.strip(" .") for s in re.split(r"[,|]", tail) if s.strip(" .")
                )
                continue
            current["logros"].append(content)
            continue
        if current["logros"]:
            current["logros"][-1] += " " + line
        else:
            current["descripcion"] = (current["descripcion"] + " " + line).strip()
    if current:
        out.append(current)

    result: list[dict[str, Any]] = []
    for item in out[:20]:
        item["logros"] = [x.strip() for x in item["logros"] if len(x.strip()) > 3][:20]
        item["skills"] = _dedupe(item["skills"])[:25]
        result.append(item)
    for i, item in enumerate(result):
        item["orden"] = i
    return result


def _project_info(line: str) -> dict[str, Any]:
    raw = line.strip()
    url = ""
    m = re.search(r"https?://\S+|(?:www\.)?(?:github|gitlab)\.com/\S+", raw, re.IGNORECASE)
    if m:
        url = m.group(0).rstrip(".,);]")
        raw = raw.replace(m.group(0), "").strip(" -–—|(),")
    parts = [p.strip() for p in re.split(r"\s*[|—–]\s*", raw) if p.strip()]
    return {
        "nombre": (parts[0] if parts else raw)[:120],
        "descripcion": (" ".join(parts[1:]) if len(parts) > 1 else "")[:600],
        "url": url[:300],
        "fecha_inicio": "", "fecha_fin": "",
        "logros": [], "skills": [], "destacado": 0,
    }


def _split_projects(lines: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    last_bullet = False
    after_blank = False
    tech_re = re.compile(r"^(tecnolog|tech|stack|habilidades|skills|herramientas)", re.IGNORECASE)
    for raw in lines:
        line = raw.strip()
        if not line:
            last_bullet = False
            after_blank = True
            continue
        bullet = re.match(r"^(?:[•\u2022\-*]\s+|o\s+)(.*)$", line)
        if bullet:
            content = bullet.group(1).strip()
            last_bullet = True
            after_blank = False
            if current is None:
                current = _project_info(content)
                continue
            if tech_re.match(content):
                tail = content.split(":", 1)[1] if ":" in content else re.sub(
                    r"^(tecnolog\w*|tech\w*|stack|habilidades|skills|herramientas)\s*",
                    "", content, flags=re.IGNORECASE,
                )
                current["skills"].extend(
                    s.strip() for s in re.split(r"[,|/]", tail) if s.strip()
                )
                continue
            current["logros"].append(content)
            continue
        if current is not None and tech_re.match(line):
            tail = line.split(":", 1)[1] if ":" in line else re.sub(
                r"^(tecnolog\w*|tech\w*|stack|habilidades|skills|herramientas)\s*",
                "", line, flags=re.IGNORECASE,
            )
            current["skills"].extend(
                s.strip() for s in re.split(r"[,|/]", tail) if s.strip()
            )
            last_bullet = False
            after_blank = False
            continue
        if _is_date_line(line) and current is not None:
            inicio, fin, _ = _split_dates(line)
            current["fecha_inicio"] = inicio or current["fecha_inicio"]
            current["fecha_fin"] = fin or current["fecha_fin"]
            last_bullet = False
            after_blank = False
            continue
        tiene_contenido = bool(current) and any(
            current.get(k) for k in ("descripcion", "url", "logros", "skills")
        )
        is_header = (
            current is None
            or _is_entry_header(line)
            or bool(re.search(r"https?://|github\.com|gitlab\.com", line, re.IGNORECASE))
            or (last_bullet and len(line) <= 110 and not line.endswith("."))
            or (after_blank and tiene_contenido and len(line) <= 110 and not line.endswith("."))
            or (
                tiene_contenido and len(line) <= 90 and not line.endswith(".")
                and line[0].isupper()
                and not re.match(r"^(descrip|logr|incluye|permite|cuenta|esta|este)\b", line, re.IGNORECASE)
            )
        )
        if is_header:
            if current is not None:
                out.append(current)
            current = _project_info(line)
            last_bullet = False
            after_blank = False
            continue
        if current is not None:
            if current["logros"]:
                current["logros"][-1] += " " + line
            else:
                current["descripcion"] = (current["descripcion"] + " " + line).strip()
        last_bullet = False
        after_blank = False
    if current is not None:
        out.append(current)
    result: list[dict[str, Any]] = []
    for item in out[:12]:
        item["logros"] = [x.strip() for x in item["logros"] if len(x.strip()) > 3][:20]
        item["skills"] = _dedupe(item["skills"])[:25]
        result.append(item)
    for i, item in enumerate(result):
        item["orden"] = i
    return result


def _split_simple(lines: list[str], first: str, second: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for ln in lines:
        clean = ln.strip(" •-*–\t")
        if not clean:
            continue
        if DATE_RE.search(clean) and ("|" in clean or len(clean) < 60):
            if current:
                out.append(current)
            inicio, fin, _ = _split_dates(clean)
            rest = DATE_RE.sub("", clean, count=1).strip(" -–|\t")
            parts = [p.strip() for p in rest.split("|") if p.strip()]
            current = {
                first: (parts[0] if parts else rest)[:120],
                second: (parts[1] if len(parts) > 1 else "")[:120],
                "fecha_inicio": inicio, "fecha_fin": fin,
                "descripcion": "", "orden": len(out),
            }
        elif current:
            current["descripcion"] = (current.get("descripcion", "") + " " + clean).strip()
        else:
            current = {first: clean[:120], second: "", "fecha_inicio": "", "fecha_fin": "", "descripcion": "", "orden": 0}
    if current:
        out.append(current)
    for i, item in enumerate(out):
        item["orden"] = i
    return out[:12]


def _dedupe(items: list[str]) -> list[str]:
    kept: list[str] = []
    for raw in items:
        value = str(raw).strip().rstrip(".,;")
        if not value:
            continue
        key = value.casefold()
        if any(key == k.casefold() or k.casefold() in key for k in kept):
            continue
        kept = [k for k in kept if key not in k.casefold()]
        kept.append(value)
    return kept
