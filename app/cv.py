"""Generación de CV compatible con ATS.

Reglas ATS aplicadas: una sola columna, sin tablas, sin gráficos, sin cuadros
de texto, encabezados estándar, viñetas simples y fuentes comunes.

La personalización NUNCA inventa datos: solo reordena y destaca el contenido
literal que el candidato guardó en su perfil.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

HEADINGS = {
    "es": {
        "contacto": "DATOS DE CONTACTO", "resumen": "PERFIL PROFESIONAL",
        "exp": "EXPERIENCIA LABORAL", "edu": "EDUCACIÓN",
        "skills": "HABILIDADES", "langs": "IDIOMAS", "certs": "CERTIFICACIONES",
        "proyectos": "PROYECTOS",
    },
    "en": {
        "contacto": "CONTACT", "resumen": "PROFESSIONAL SUMMARY",
        "exp": "WORK EXPERIENCE", "edu": "EDUCATION",
        "skills": "SKILLS", "langs": "LANGUAGES", "certs": "CERTIFICATIONS",
        "proyectos": "PROJECTS",
    },
    "pt": {
        "contacto": "CONTATO", "resumen": "RESUMO PROFISSIONAL",
        "exp": "EXPERIÊNCIA PROFISSIONAL", "edu": "EDUCAÇÃO",
        "skills": "HABILIDADES", "langs": "IDIOMAS", "certs": "CERTIFICAÇÕES",
        "proyectos": "PROJETOS",
    },
    "fr": {
        "contacto": "COORDONNÉES", "resumen": "RÉSUMÉ PROFESSIONNEL",
        "exp": "EXPÉRIENCE PROFESSIONNELLE", "edu": "FORMATION",
        "skills": "COMPÉTENCES", "langs": "LANGUES", "certs": "CERTIFICATIONS",
        "proyectos": "PROJETS",
    },
    "de": {
        "contacto": "KONTAKT", "resumen": "PROFIL",
        "exp": "BERUFSERFAHRUNG", "edu": "AUSBILDUNG",
        "skills": "FÄHIGKEITEN", "langs": "SPRACHEN", "certs": "ZERTIFIKATE",
        "proyectos": "PROJEKTE",
    },
}
STOP = {"de", "la", "el", "los", "las", "un", "una", "que", "con", "para", "en", "por", "del", "y", "o", "the", "and", "for", "with", "you", "our"}


def _tokens(text: str) -> set[str]:
    words = (w.strip(".-/+#") for w in re.findall(r"[a-záéíóúñü0-9+#./-]+", str(text).lower()))
    return {w for w in words if len(w) > 2 and w not in STOP}


def _relevance(text: str, keywords: set[str]) -> int:
    return len(_tokens(text) & keywords)


def _valid_tailored(
    tailored: dict[str, Any] | None,
    profile: dict[str, Any],
    experiencias: list[dict[str, Any]],
    skills: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Acepta la propuesta de IA solo si todo el texto es literal del perfil."""
    if not tailored:
        return None
    resumen_original = str(profile.get("resumen", "")).strip()
    literales = {resumen_original}
    for e in experiencias:
        literales.update(str(x).strip() for x in (e.get("logros") or []))
    literales.update(str(s.get("nombre", "")).strip() for s in skills)
    literales.discard("")

    def limpiar(value: Any) -> list[str]:
        return [str(x).strip() for x in (value or []) if str(x).strip()]

    resumen = str(tailored.get("resumen", "")).strip()
    if resumen and resumen not in resumen_original and resumen not in literales:
        return None

    por_exp: dict[Any, list[str]] = {}
    for item in tailored.get("experiencias") or []:
        if not isinstance(item, dict):
            return None
        logros = limpiar(item.get("logros"))
        if any(x not in literales for x in logros):
            return None
        por_exp[item.get("id")] = logros

    orden_skills = limpiar(tailored.get("skills"))
    if any(x not in literales for x in orden_skills):
        return None
    return {"resumen": resumen, "experiencias": por_exp, "skills": orden_skills}


def build_cv(
    profile: dict[str, Any],
    experiencias: list[dict[str, Any]],
    educacion: list[dict[str, Any]],
    idiomas: list[dict[str, Any]],
    certificaciones: list[dict[str, Any]],
    skills: list[dict[str, Any]],
    job: dict[str, Any] | None = None,
    language: str = "es",
    tailored: dict[str, Any] | None = None,
    proyectos: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    job = job or {}
    lang = language if language in HEADINGS else "en"
    h = HEADINGS[lang]

    keywords = _tokens(" ".join([
        job.get("titulo", ""), job.get("detalle", ""),
        " ".join(job.get("requisitos", []) or []),
        " ".join(job.get("idiomas", []) or []),
    ]))

    # --- contacto (solo datos existentes) ---
    contact: list[str] = []
    for label, key in [
        ("Email", "email"), ("Teléfono", "telefono"), ("Ubicación", "ubicacion"),
        ("LinkedIn", "linkedin"), ("GitHub", "github"), ("Web", "web"),
    ]:
        value = str(profile.get(key, "")).strip()
        if value:
            contact.append(f"{label}: {value}")

    # La propuesta de IA se usa solo si todo su texto existe literalmente en el perfil.
    propuesta = _valid_tailored(tailored, profile, experiencias, skills)

    # --- resumen (texto literal del perfil) ---
    summary = (propuesta["resumen"] if propuesta and propuesta["resumen"] else str(profile.get("resumen", "")).strip())

    # --- experiencia: reordenar logros y cargos por relevancia ---
    exp_blocks: list[dict[str, Any]] = []
    for e in sorted(experiencias, key=lambda x: -_relevance(
        " ".join([x.get("cargo", "")] + list(x.get("logros", []) or []) + list(x.get("skills", []) or [])), keywords
    )):
        logros = list(e.get("logros", []) or [])
        if propuesta and e.get("id") in propuesta["experiencias"]:
            preferidos = propuesta["experiencias"][e.get("id")]
            logros = [b for b in preferidos if b in logros] + [b for b in logros if b not in preferidos]
        else:
            logros.sort(key=lambda b: -_relevance(b, keywords))
        exp_blocks.append({
            "titulo": str(e.get("cargo", "")).strip(),
            "empresa": str(e.get("empresa", "")).strip(),
            "ubicacion": str(e.get("ubicacion", "")).strip(),
            "modalidad": str(e.get("modalidad", "")).strip(),
            "fecha_inicio": str(e.get("fecha_inicio", "")).strip(),
            "fecha_fin": ("Actual" if lang == "es" else "Present") if e.get("actual") else str(e.get("fecha_fin", "")).strip(),
            "logros": [str(x).strip() for x in logros if str(x).strip()],
        })

    # --- educación, idiomas, certs, skills (reordenados, no inventados) ---
    edu_blocks = [{
        "titulo": str(x.get("titulo", "")).strip(),
        "institucion": str(x.get("institucion", "")).strip(),
        "fecha_inicio": str(x.get("fecha_inicio", "")).strip(),
        "fecha_fin": str(x.get("fecha_fin", "")).strip(),
        "descripcion": str(x.get("descripcion", "")).strip(),
    } for x in sorted(educacion, key=lambda x: -_relevance(str(x.get("titulo", "")), keywords))]

    lang_blocks = [{
        "nombre": str(x.get("nombre", "")).strip(),
        "nivel": str(x.get("nivel", "")).strip(),
    } for x in idiomas if str(x.get("nombre", "")).strip()]

    cert_blocks = [{
        "nombre": str(x.get("nombre", "")).strip(),
        "emisor": str(x.get("emisor", "")).strip(),
        "fecha": str(x.get("fecha", "")).strip(),
    } for x in certificaciones if str(x.get("nombre", "")).strip()]

    skill_names = [str(x.get("nombre", "")).strip() for x in skills if str(x.get("nombre", "")).strip()]
    if propuesta and propuesta["skills"]:
        orden = propuesta["skills"]
        skill_names = [s for s in orden if s in skill_names] + [s for s in skill_names if s not in orden]
    else:
        skill_names.sort(key=lambda s: -_relevance(s, keywords))

    # --- proyectos personales: solo los marcados o los relevantes a la oferta ---
    proy_blocks: list[dict[str, Any]] = []
    for p in sorted(
        proyectos or [],
        key=lambda x: (-int(bool(x.get("destacado"))), -_relevance(
            " ".join([x.get("nombre", ""), x.get("descripcion", "")] + list(x.get("logros", []) or []) + list(x.get("skills", []) or [])), keywords
        )),
    ):
        texto = " ".join([p.get("nombre", ""), p.get("descripcion", "")] + list(p.get("logros", []) or []) + list(p.get("skills", []) or []))
        if not p.get("destacado") and _relevance(texto, keywords) == 0:
            continue
        proy_blocks.append({
            "nombre": str(p.get("nombre", "")).strip(),
            "descripcion": str(p.get("descripcion", "")).strip(),
            "logros": [str(x).strip() for x in (p.get("logros") or []) if str(x).strip()],
            "skills": [str(x).strip() for x in (p.get("skills") or []) if str(x).strip()],
            "url": str(p.get("url", "")).strip(),
            "fecha_inicio": str(p.get("fecha_inicio", "")).strip(),
            "fecha_fin": str(p.get("fecha_fin", "")).strip(),
            "destacado": bool(p.get("destacado")),
        })
    proy_blocks = proy_blocks[:5]

    return {
        "idioma": lang,
        "headings": h,
        "nombre": str(profile.get("nombre", "")).strip(),
        "titulo_profesional": str(profile.get("titulo", "")).strip(),
        "contacto": contact,
        "resumen": summary,
        "experiencia": exp_blocks,
        "educacion": edu_blocks,
        "idiomas": lang_blocks,
        "certificaciones": cert_blocks,
        "proyectos": proy_blocks,
        "skills": skill_names,
        "keywords": sorted(keywords),
        "destacados": sorted(keywords & _tokens(" ".join(
            [profile.get("resumen", "")] +
            [b for e in exp_blocks for b in e["logros"]] +
            skill_names
        ))),
    }


def to_text(cv: dict[str, Any]) -> str:
    h = cv["headings"]
    out: list[str] = []
    if cv["nombre"]:
        out.append(cv["nombre"].upper())
    if cv.get("titulo_profesional", "").strip():
        out.append(cv["titulo_profesional"].strip())
    if cv["contacto"]:
        out.append("")
        out.append(h["contacto"])
        out.extend(cv["contacto"])
    if cv["resumen"]:
        out.append("")
        out.append(h["resumen"])
        out.append(cv["resumen"])
    if cv["experiencia"]:
        out.append("")
        out.append(h["exp"])
        for e in cv["experiencia"]:
            head = e["titulo"]
            if e["empresa"]:
                head += f" — {e['empresa']}"
            dates = " – ".join(x for x in [e["fecha_inicio"], e["fecha_fin"]] if x)
            if dates:
                head += f" | {dates}"
            if e["ubicacion"] or e["modalidad"]:
                head += " | " + ", ".join(x for x in [e["ubicacion"], e["modalidad"]] if x)
            out.append(head)
            out.extend(f"- {b}" for b in e["logros"])
            out.append("")
    proyectos = cv.get("proyectos") or []
    if proyectos:
        out.append(h.get("proyectos") or "PROYECTOS")
        for p in proyectos:
            line = p["nombre"]
            dates = " – ".join(x for x in [p.get("fecha_inicio", ""), p.get("fecha_fin", "")] if x)
            if dates:
                line += f" | {dates}"
            if p.get("url"):
                line += f" | {p['url']}"
            out.append(line)
            if p.get("descripcion"):
                out.append(f"- {p['descripcion']}")
            if p.get("skills"):
                out.append(f"- Tecnologías: {', '.join(p['skills'])}")
            out.extend(f"- {b}" for b in p.get("logros", []))
        out.append("")
    if cv["educacion"]:
        out.append(h["edu"])
        for e in cv["educacion"]:
            line = e["titulo"]
            if e["institucion"]:
                line += f" — {e['institucion']}"
            dates = " – ".join(x for x in [e["fecha_inicio"], e["fecha_fin"]] if x)
            if dates:
                line += f" | {dates}"
            out.append(line)
            if e["descripcion"]:
                out.append(f"- {e['descripcion']}")
        out.append("")
    if cv["skills"]:
        out.append(h["skills"])
        out.append(", ".join(cv["skills"]))
        out.append("")
    if cv["idiomas"]:
        out.append(h["langs"])
        out.extend(f"{x['nombre']}: {x['nivel']}".rstrip(": ") for x in cv["idiomas"])
        out.append("")
    if cv["certificaciones"]:
        out.append(h["certs"])
        for c in cv["certificaciones"]:
            line = c["nombre"]
            if c["emisor"]:
                line += f" — {c['emisor']}"
            if c["fecha"]:
                line += f" | {c['fecha']}"
            out.append(line)
    return "\n".join(out).strip() + "\n"


def to_markdown(cv: dict[str, Any]) -> str:
    h = cv["headings"]
    out: list[str] = []
    name = cv["nombre"] or "Currículum"
    out.append(f"# {name}")
    if cv.get("titulo_profesional", "").strip():
        out.append(f"*{cv['titulo_profesional'].strip()}*")
    if cv["contacto"]:
        out.append("\n" + " | ".join(cv["contacto"]))
    if cv["resumen"]:
        out.append(f"\n## {h['resumen']}\n\n{cv['resumen']}")
    if cv["experiencia"]:
        out.append(f"\n## {h['exp']}")
        for e in cv["experiencia"]:
            dates = " – ".join(x for x in [e["fecha_inicio"], e["fecha_fin"]] if x)
            out.append(f"\n### {e['titulo']}" + (f" — {e['empresa']}" if e["empresa"] else ""))
            if dates or e["ubicacion"] or e["modalidad"]:
                out.append(", ".join(x for x in [dates, e["ubicacion"], e["modalidad"]] if x))
            out.extend(f"- {b}" for b in e["logros"])
    proyectos = cv.get("proyectos") or []
    if proyectos:
        out.append(f"\n## {h.get('proyectos') or 'PROYECTOS'}")
        for p in proyectos:
            dates = " – ".join(x for x in [p.get("fecha_inicio", ""), p.get("fecha_fin", "")] if x)
            meta = " | ".join(x for x in [dates, p.get("url", "")] if x)
            out.append(f"\n### {p['nombre']}" + (f" ({meta})" if meta else ""))
            if p.get("descripcion"):
                out.append(p["descripcion"])
            if p.get("skills"):
                out.append(f"**Tecnologías:** {', '.join(p['skills'])}")
            out.extend(f"- {b}" for b in p.get("logros", []))
    if cv["educacion"]:
        out.append(f"\n## {h['edu']}")
        for e in cv["educacion"]:
            out.append(f"- **{e['titulo']}**" + (f" — {e['institucion']}" if e["institucion"] else ""))
    if cv["skills"]:
        out.append(f"\n## {h['skills']}\n\n{', '.join(cv['skills'])}")
    if cv["idiomas"]:
        out.append(f"\n## {h['langs']}\n")
        out.extend(f"- {x['nombre']}: {x['nivel']}".rstrip(": ") for x in cv["idiomas"])
    if cv["certificaciones"]:
        out.append(f"\n## {h['certs']}")
        out.extend(f"- {c['nombre']}" + (f" — {c['emisor']}" if c["emisor"] else "") for c in cv["certificaciones"])
    return "\n".join(out).strip() + "\n"


def to_html(cv: dict[str, Any]) -> str:
    """HTML imprimible en una sola columna (imprimir a PDF desde el navegador)."""
    h = cv["headings"]
    e = html.escape
    parts = ["<!doctype html><html lang='" + cv["idioma"] + "'><head><meta charset='utf-8'>",
             "<title>CV</title><style>",
             "@page{size:A4;margin:16mm}",
             "body{font-family:Arial,Calibri,sans-serif;font-size:10.5pt;line-height:1.35;color:#111;max-width:800px;margin:0 auto}",
             "h1{font-size:19pt;margin:0 0 2pt;text-transform:uppercase;letter-spacing:.5pt}",
             "h2{font-size:11pt;text-transform:uppercase;border-bottom:1px solid #333;padding-bottom:2pt;margin:14pt 0 6pt}",
             "h3{font-size:10.5pt;margin:8pt 0 1pt}.meta{color:#444;font-size:9.5pt;margin:2pt 0}",
             "ul{margin:2pt 0 6pt;padding-left:16pt}li{margin:1pt 0}",
             "p{margin:2pt 0}</style></head><body>"]
    if cv["nombre"]:
        parts.append(f"<h1>{e(cv['nombre'])}</h1>")
    if cv.get("titulo_profesional", "").strip():
        parts.append(f"<p class='meta'>{e(cv['titulo_profesional'].strip())}</p>")
    if cv["contacto"]:
        parts.append("<p class='meta'>" + " | ".join(e(x) for x in cv["contacto"]) + "</p>")
    if cv["resumen"]:
        parts.append(f"<h2>{e(h['resumen'])}</h2><p>{e(cv['resumen'])}</p>")
    if cv["experiencia"]:
        parts.append(f"<h2>{e(h['exp'])}</h2>")
        for x in cv["experiencia"]:
            head = e(x["titulo"]) + (f" — {e(x['empresa'])}" if x["empresa"] else "")
            parts.append(f"<h3>{head}</h3>")
            meta = ", ".join(e(y) for y in [x["fecha_inicio"], x["fecha_fin"], x["ubicacion"], x["modalidad"]] if y)
            if meta:
                parts.append(f"<p class='meta'>{meta}</p>")
            parts.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in x["logros"]) + "</ul>")
    proyectos = cv.get("proyectos") or []
    if proyectos:
        parts.append(f"<h2>{e(h.get('proyectos') or 'PROYECTOS')}</h2>")
        for p in proyectos:
            dates = " – ".join(x for x in [p.get("fecha_inicio", ""), p.get("fecha_fin", "")] if x)
            meta = " | ".join(x for x in [dates, p.get("url", "")] if x)
            head = e(p["nombre"]) + (f" ({e(meta)})" if meta else "")
            parts.append(f"<h3>{head}</h3>")
            items = ([p["descripcion"]] if p.get("descripcion") else []) + p.get("logros", [])
            if p.get("skills"):
                items.append("Tecnologías: " + ", ".join(p["skills"]))
            parts.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in items) + "</ul>")
    if cv["educacion"]:
        parts.append(f"<h2>{e(h['edu'])}</h2>")
        for x in cv["educacion"]:
            parts.append(f"<p><b>{e(x['titulo'])}</b>" + (f" — {e(x['institucion'])}" if x["institucion"] else "") + "</p>")
    if cv["skills"]:
        parts.append(f"<h2>{e(h['skills'])}</h2><p>{e(', '.join(cv['skills']))}</p>")
    if cv["idiomas"]:
        parts.append(f"<h2>{e(h['langs'])}</h2><ul>" + "".join(
            f"<li>{e(x['nombre'])}: {e(x['nivel'])}</li>" for x in cv["idiomas"]) + "</ul>")
    if cv["certificaciones"]:
        parts.append(f"<h2>{e(h['certs'])}</h2><ul>" + "".join(f"<li>{e(c['nombre'])}</li>" for c in cv["certificaciones"]) + "</ul>")
    parts.append("</body></html>")
    return "\n".join(parts)


def to_docx(cv: dict[str, Any], path: Path) -> Path:
    """DOCX de una columna, sin tablas ni encabezados, listo para ATS."""
    from docx import Document
    from docx.shared import Pt

    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    if cv["nombre"]:
        p = doc.add_paragraph()
        r = p.add_run(cv["nombre"].upper())
        r.bold = True
        r.font.size = Pt(16)
    if cv.get("titulo_profesional", "").strip():
        p = doc.add_paragraph(cv["titulo_profesional"].strip())
        p.runs[0].italic = True
    if cv["contacto"]:
        doc.add_paragraph(" | ".join(cv["contacto"]))

    def heading(text: str) -> None:
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(11)

    if cv["resumen"]:
        heading(cv["headings"]["resumen"])
        doc.add_paragraph(cv["resumen"])
    if cv["experiencia"]:
        heading(cv["headings"]["exp"])
        for x in cv["experiencia"]:
            line = x["titulo"] + (f" — {x['empresa']}" if x["empresa"] else "")
            p = doc.add_paragraph()
            p.add_run(line).bold = True
            meta = ", ".join(y for y in [x["fecha_inicio"], x["fecha_fin"], x["ubicacion"], x["modalidad"]] if y)
            if meta:
                doc.add_paragraph(meta)
            for b in x["logros"]:
                doc.add_paragraph(b, style="List Bullet")
    proyectos = cv.get("proyectos") or []
    if proyectos:
        heading(cv.get("headings", {}).get("proyectos") or "PROYECTOS")
        for p in proyectos:
            dates = " – ".join(x for x in [p.get("fecha_inicio", ""), p.get("fecha_fin", "")] if x)
            meta = " | ".join(x for x in [dates, p.get("url", "")] if x)
            doc.add_paragraph(p["nombre"] + (f" ({meta})" if meta else "")).runs[0].bold = True
            if p.get("descripcion"):
                doc.add_paragraph(p["descripcion"])
            if p.get("skills"):
                doc.add_paragraph("Tecnologías: " + ", ".join(p["skills"]))
            for b in p.get("logros", []):
                doc.add_paragraph(b, style="List Bullet")
    if cv["educacion"]:
        heading(cv["headings"]["edu"])
        for x in cv["educacion"]:
            p = doc.add_paragraph()
            p.add_run(x["titulo"]).bold = True
            if x["institucion"]:
                p.add_run(" — " + x["institucion"])
            if x["descripcion"]:
                doc.add_paragraph(x["descripcion"])
    if cv["skills"]:
        heading(cv["headings"]["skills"])
        doc.add_paragraph(", ".join(cv["skills"]))
    if cv["idiomas"]:
        heading(cv["headings"]["langs"])
        for x in cv["idiomas"]:
            doc.add_paragraph(f"{x['nombre']}: {x['nivel']}".rstrip(": "))
    if cv["certificaciones"]:
        heading(cv["headings"]["certs"])
        for c in cv["certificaciones"]:
            doc.add_paragraph(c["nombre"] + (f" — {c['emisor']}" if c["emisor"] else ""))

    doc.save(str(path))
    return path
