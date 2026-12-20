"""Importación de CVs existentes (txt / docx / pdf) a datos editables.

El parser es heurístico: extrae lo que puede y deja que el usuario lo afine
en el formulario. Nunca inventa contenido; solo reorganiza lo que ya escribió.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .ai import LANG_NAMES, SKILL_VOCAB

SECTION_HEADERS = {
    "experiencia": ["experiencia", "experiencia laboral", "experiencia profesional", "work experience", "employment", "career"],
    "educacion": ["educación", "educacion", "formación", "formacion", "education", "academic"],
    "skills": ["habilidades", "competencias", "skills", "technical skills", "tecnologías", "tecnologias"],
    "idiomas": ["idiomas", "languages", "idioma"],
    "certificacion": ["certificaciones", "certificados", "certifications", "cursos"],
    "resumen": ["resumen", "perfil", "about me", "summary", "profile"],
}

DATE_RE = re.compile(
    r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|"
    r"\d{1,2}\s+de\s+\w+\s+de\s+\d{4}|\b(?:19|20)\d{2}\b\s*[-–a]\s*(?:\b(?:19|20)\d{2}\b|actual|present|hoy))",
    re.IGNORECASE,
)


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


def parse_cv(text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln]
    result: dict[str, Any] = {
        "profile": {},
        "experiencias": [],
        "educacion": [],
        "idiomas": [],
        "certificaciones": [],
        "skills": [],
        "texto": text,
    }

    joined = "\n".join(non_empty)
    profile = result["profile"]
    m = re.search(r"[\w.+-]+@[\w.-]+\.\w+", joined)
    if m:
        profile["email"] = m.group(0)
    m = re.search(r"(?:\+?\d[\d\s().-]{7,}\d)", joined)
    if m and len(re.sub(r"\D", "", m.group(0))) >= 9:
        profile["telefono"] = m.group(0).strip()
    m = re.search(r"https?://(?:www\.)?linkedin\.com/\S+", joined)
    if m:
        profile["linkedin"] = m.group(0).rstrip(".,)")
    m = re.search(r"https?://(?:www\.)?github\.com/\S+", joined)
    if m:
        profile["github"] = m.group(0).rstrip(".,)")
    if non_empty:
        candidate = non_empty[0]
        if "@" not in candidate and len(candidate) < 80 and not DATE_RE.search(candidate):
            profile["nombre"] = candidate

    # Separar por encabezados de sección.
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
    result["skills"] = [{"nombre": s, "categoria": "", "nivel": ""} for s in dict.fromkeys(found)]

    return result


def _match_header(line: str) -> str | None:
    clean = line.strip().strip(":").lower()
    if not clean or len(clean) > 45:
        return None
    for key, variants in SECTION_HEADERS.items():
        if any(clean == v or clean.startswith(v) for v in variants):
            return key
    return None


def _split_experience(lines: list[str]) -> list[dict[str, Any]]:
    blocks: list[list[str]] = []
    current: list[str] = []
    for ln in lines:
        if not ln.strip():
            continue
        if DATE_RE.search(ln) and current:
            blocks.append(current)
            current = [ln]
        else:
            current.append(ln)
    if current:
        blocks.append(current)

    out: list[dict[str, Any]] = []
    for block in blocks[:12]:
        dates = DATE_RE.findall(" ".join(block))
        date_str = dates[0] if dates else ""
        parts = [ln.strip(" •-*–\t") for ln in block if ln.strip()]
        if not parts:
            continue
        header = parts[0]
        clean_header = re.sub(DATE_RE, "", header).strip(" -–|\t")
        if clean_header:
            header = clean_header
        fecha_inicio, fecha_fin = _split_dates(date_str)
        logros = [p for p in parts[1:] if len(p) > 8]
        out.append({
            "cargo": header[:120],
            "empresa": "",
            "ubicacion": "",
            "modalidad": "",
            "fecha_inicio": fecha_inicio,
            "fecha_fin": fecha_fin,
            "actual": 1 if re.search(r"actual|present|hoy|now", date_str, re.IGNORECASE) else 0,
            "descripcion": "",
            "logros": logros[:15],
            "skills": [],
            "orden": len(out),
        })
    return out


def _split_dates(date_str: str) -> tuple[str, str]:
    if not date_str:
        return "", ""
    parts = re.split(r"\s*[-–a]\s*", date_str, maxsplit=1)
    return parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""


def _split_simple(lines: list[str], first: str, second: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for ln in lines:
        clean = ln.strip(" •-*–\t")
        if not clean:
            continue
        if DATE_RE.search(clean) and current:
            out.append(current)
            current = {}
        if not current:
            current = {first: clean[:120], second: "", "descripcion": "", "orden": len(out)}
        else:
            current["descripcion"] = (current.get("descripcion", "") + " " + clean).strip()
    if current:
        out.append(current)
    for i, item in enumerate(out):
        item["orden"] = i
    return out[:12]
