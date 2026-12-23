"""JobFinder — aplicación local para organizar experiencia, ofertas y CVs ATS."""
from __future__ import annotations

import json
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import quote, urlencode
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Request, UploadFile, File
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import ai, db, parsers
from . import cv as cvlib

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"
UPLOADS_DIR = BASE_DIR / "data" / "uploads"
CV_DIR = BASE_DIR / "data" / "cv"
for d in (UPLOADS_DIR, CV_DIR):
    d.mkdir(parents=True, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    # Las vistas previas abandonadas se conservan 30 días y luego se limpian.
    with db.db() as conn:
        conn.execute("DELETE FROM importacion WHERE created_at < datetime('now', '-30 days')")
    yield


def _pendientes() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in db.get_all("importacion", "created_at DESC"):
        try:
            data = json.loads(row["data"])
        except (ValueError, TypeError):
            continue
        perfil = data.get("profile") or {}
        out.append({
            "id": row["id"], "creado": row["created_at"],
            "nombre": perfil.get("nombre", ""),
            "experiencias": len(data.get("experiencias") or []),
            "proyectos": len(data.get("proyectos") or []),
            "metodo": data.get("metodo", "reglas"),
        })
    return out


app = FastAPI(title="JobFinder", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


# ---------------------------------------------------------------- helpers ----

def lines(value: str | None) -> list[str]:
    return [x.strip() for x in (value or "").splitlines() if x.strip()]


def _oferta_label(oferta: dict[str, Any]) -> str:
    """Texto del combo de ofertas: empresa - fecha - cargo."""
    empresa = str(oferta.get("empresa") or "").strip()
    fecha = str(oferta.get("fecha_publicacion") or "").strip()
    if not fecha:
        fecha = str(oferta.get("fecha_captura") or "")[:10]
    cargo = str(oferta.get("titulo") or "").strip()
    return " - ".join(x for x in (empresa, fecha, cargo) if x) or f"Oferta {oferta.get('id', '')}"


def _ofertas_opciones() -> list[dict[str, Any]]:
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")
    return [{"id": o["id"], "label": _oferta_label(o)} for o in ofertas]


def _append_unique(items: list[Any], value: Any) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    existing = {str(x).strip().casefold() for x in items}
    if text.casefold() in existing:
        return False
    items.append(text)
    return True


def ctx(request: Request, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "request": request,
        "ia": ai.provider_status(),
        "counts": {
            "experiencias": len(db.get_all("experiencia")),
            "ofertas": len(db.get_all("oferta", "fecha_captura DESC, id DESC")),
        },
    }
    base.update(extra)
    return base


SECCIONES: dict[str, dict[str, Any]] = {
    "experiencia": {
        "fields": ["cargo", "empresa", "ubicacion", "modalidad", "fecha_inicio", "fecha_fin", "descripcion"],
        "lists": ["logros", "skills"],
        "bools": ["actual"],
        "order": True,
    },
    "proyecto": {
        "fields": ["nombre", "descripcion", "url", "fecha_inicio", "fecha_fin"],
        "lists": ["logros", "skills"],
        "bools": ["destacado"],
        "order": True,
    },
    "educacion": {
        "fields": ["titulo", "institucion", "fecha_inicio", "fecha_fin", "descripcion"],
        "lists": [], "bools": [], "order": True,
    },
    "idioma": {
        "fields": ["nombre", "nivel", "descripcion"],
        "lists": [], "bools": [], "order": True,
    },
    "certificacion": {
        "fields": ["nombre", "emisor", "fecha", "url"],
        "lists": [], "bools": [], "order": True,
    },
    "skill": {
        "fields": ["nombre", "categoria", "nivel"],
        "lists": [], "bools": [], "order": True,
    },
}


# ------------------------------------------------------------------ home ----

_MONTHS_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12,
}
_PRESENT_WORDS = {"presente", "actual", "actualidad", "hoy", "present", "current", "now"}
_ACCENTS = str.maketrans("áéíóúüñ", "aeiouun")


def _parse_month(value: str | None) -> tuple[int, int] | None:
    """Interpreta 'Junio 2026', '2026-06', '2026' o 'Presente' como (año, mes)."""
    text = str(value or "").strip().lower().translate(_ACCENTS)
    if not text:
        return None
    if text in _PRESENT_WORDS:
        now = datetime.now()
        return now.year, now.month
    m = re.match(r"^(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?$", text)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        return (year, month) if 1 <= month <= 12 else None
    if re.match(r"^\d{4}$", text):
        return int(text), 1
    clean = re.sub(r"\bde\b", " ", re.sub(r"[,.]", " ", text))
    parts = clean.split()
    if len(parts) == 2:
        if parts[0] in _MONTHS_ES and parts[1].isdigit():
            return int(parts[1]), _MONTHS_ES[parts[0]]
        if parts[1] in _MONTHS_ES and parts[0].isdigit():
            return int(parts[0]), _MONTHS_ES[parts[1]]
    return None


def _experiencia_total_meses(experiencias: list[dict[str, Any]]) -> int:
    """Meses acumulados de experiencia, uniendo tramos solapados sin duplicar."""
    now = datetime.now()
    now_index = now.year * 12 + (now.month - 1)
    intervals: list[tuple[int, int]] = []
    for e in experiencias:
        start = _parse_month(e.get("fecha_inicio"))
        if not start:
            continue
        if e.get("actual"):
            end = (now.year, now.month)
        else:
            end = _parse_month(e.get("fecha_fin"))
        if not end:
            continue
        s = start[0] * 12 + (start[1] - 1)
        en = end[0] * 12 + (end[1] - 1)
        if en < s or en > now_index + 12:  # descarta fechas invertidas o imposibles
            continue
        intervals.append((s, en))
    if not intervals:
        return 0
    intervals.sort()
    merged: list[list[int]] = []
    for s, en in intervals:
        if merged and s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], en)
        else:
            merged.append([s, en])
    return sum(en - s + 1 for s, en in merged)


def _dashboard_metrics() -> dict[str, Any]:
    experiencias = db.get_all("experiencia")
    proyectos = db.get_all("proyecto")
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")
    cv_versions = db.get_all("cv_version", "id DESC")
    previews = db.get_all("oferta_preview", "id DESC")
    preguntas = db.get_all("entrevista", "id DESC")
    marcadores = db.get_all("marcador", "id DESC")

    total_meses = _experiencia_total_meses(experiencias)
    anios, meses = divmod(total_meses, 12)
    if anios:
        detalle = f"{anios} año{'s' if anios != 1 else ''}"
        if meses:
            detalle += f" y {meses} mes{'es' if meses != 1 else ''}"
        exp_card = {
            "valor": str(anios),
            "unidad": "año" if anios == 1 else "años",
            "detalle": detalle,
        }
    elif total_meses:
        exp_card = {
            "valor": str(total_meses),
            "unidad": "mes" if total_meses == 1 else "meses",
            "detalle": "calculado con las fechas de tus cargos",
        }
    else:
        exp_card = {
            "valor": "—", "unidad": "",
            "detalle": "agrega fechas a tus cargos para calcularlo",
        }

    skill_counts: dict[str, int] = {}
    skill_names: dict[str, str] = {}
    for item in list(experiencias) + list(proyectos):
        seen: set[str] = set()
        for raw in item.get("skills") or []:
            name = str(raw).strip()
            key = name.casefold()
            if not name or key in seen:
                continue
            seen.add(key)
            skill_counts[key] = skill_counts.get(key, 0) + 1
            skill_names.setdefault(key, name)
    ordered = sorted(
        skill_counts.items(), key=lambda kv: (-kv[1], skill_names[kv[0]].casefold()))
    max_count = ordered[0][1] if ordered else 0
    top_skills = [{
        "nombre": skill_names[k],
        "count": c,
        "percent": round(c / max_count * 100) if max_count else 0,
    } for k, c in ordered[:10]]

    estados_conocidos = ["Nueva", "Aplicada", "Entrevista", "Rechazada", "Oferta"]
    estado_counts: dict[str, int] = {}
    for o in ofertas:
        est = str(o.get("estado") or "Nueva").strip() or "Nueva"
        estado_counts[est] = estado_counts.get(est, 0) + 1
    total_ofertas = len(ofertas)
    orden_estados = estados_conocidos + [
        e for e in estado_counts if e not in estados_conocidos
    ]
    pipeline = [{
        "estado": e,
        "count": estado_counts.get(e, 0),
        "percent": round(estado_counts.get(e, 0) / total_ofertas * 100) if total_ofertas else 0,
    } for e in orden_estados]
    aplicadas = sum(
        1 for o in ofertas
        if (str(o.get("estado") or "Nueva").strip() or "Nueva") != "Nueva"
    )
    scores: list[float] = []
    for o in ofertas:
        if o.get("compatibilidad") is not None:
            try:
                scores.append(float(o["compatibilidad"]))
            except (TypeError, ValueError):
                pass
    compatibilidad_media = round(sum(scores) / len(scores)) if scores else None

    ofertas_map = {o["id"]: o for o in ofertas}
    ultimos_cv = []
    for v in cv_versions[:5]:
        offer = ofertas_map.get(v.get("oferta_id"))
        ultimos_cv.append({
            "oferta_id": v.get("oferta_id"),
            "oferta": _oferta_label(offer) if offer else f"Oferta {v.get('oferta_id')}",
            "marca": v.get("marca") or "",
            "metodo": v.get("metodo") or "",
            "fecha": str(v.get("created_at") or "")[:16],
            "compatibilidad": v.get("compatibilidad"),
        })

    return {
        "experiencias": len(experiencias),
        "proyectos": len(proyectos),
        "educacion": len(db.get_all("educacion")),
        "idiomas": len(db.get_all("idioma")),
        "certificaciones": len(db.get_all("certificacion")),
        "skills_perfil": len(db.get_all("skill")),
        "skills_usadas_total": len(skill_counts),
        "top_skills": top_skills,
        "experiencia_card": exp_card,
        "ofertas": total_ofertas,
        "aplicadas": aplicadas,
        "en_entrevista": estado_counts.get("Entrevista", 0),
        "ofertas_analizadas": len(scores),
        "compatibilidad_media": compatibilidad_media,
        "pipeline": pipeline,
        "cv_generados": len(cv_versions),
        "previews": len(previews),
        "ultimos_cv": ultimos_cv,
        "preguntas_total": len(preguntas),
        "preguntas_respondidas": sum(
            1 for p in preguntas if str(p.get("respuesta") or "").strip()),
        "marcadores_total": len(marcadores),
        "marcadores_activos": sum(1 for m in marcadores if m.get("aceptado")),
    }


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")[:6]
    return templates.TemplateResponse(request, "dashboard.html", ctx(
        request, ofertas=ofertas, metricas=_dashboard_metrics(), active="inicio"))


# ---------------------------------------------------------------- perfil ----

@app.get("/perfil", response_class=HTMLResponse)
def perfil(request: Request, ok: str = "", tab: str = ""):
    return templates.TemplateResponse(request, "perfil.html", ctx(
        request,
        active="perfil",
        tab=tab,
        profile=db.get_profile(),
        experiencias=db.get_all("experiencia"),
        proyectos=db.get_all("proyecto"),
        educacion=db.get_all("educacion"),
        idiomas=db.get_all("idioma"),
        skills=db.get_all("skill"),
        certificaciones=db.get_all("certificacion"),
        ok=ok,
    ))


@app.post("/perfil/guardar")
async def perfil_guardar(request: Request):
    form = await request.form()
    keys = ["nombre", "email", "telefono", "ubicacion", "linkedin", "github", "web", "titulo", "resumen"]
    db.update_profile({k: str(form.get(k, "")) for k in keys})
    tab = str(form.get("tab", "personal"))
    return RedirectResponse(f"/perfil?tab={tab}&ok=Perfil+actualizado", status_code=303)


@app.post("/seccion/{table}/guardar")
async def seccion_guardar(table: str, request: Request):
    spec = SECCIONES.get(table)
    if not spec:
        return RedirectResponse("/perfil", status_code=303)
    form = await request.form()
    values: dict[str, Any] = {f: str(form.get(f, "")) for f in spec["fields"]}
    for f in spec["lists"]:
        values[f] = lines(form.get(f, ""))
    for f in spec["bools"]:
        values[f] = 1 if form.get(f) else 0
    item_id = str(form.get("id", "")).strip()
    new_id = 0
    if item_id.isdigit():
        db.update(table, int(item_id), values)
    else:
        if spec["order"]:
            values["orden"] = len(db.get_all(table)) + 1
        new_id = db.insert(table, values)
    tab = str(form.get("tab", "personal"))

    # Al crear una experiencia o un proyecto personal se abre una indagación
    # con preguntas concretas para sacar a la luz lo que el CV aún no muestra.
    if new_id and table in ("experiencia", "proyecto"):
        foco: dict[str, Any] = {"tipo": table, "id": new_id}
        if table == "experiencia":
            foco.update({
                "cargo": values.get("cargo", ""),
                "empresa": values.get("empresa", ""),
                "nombre": values.get("cargo", "") or "ese trabajo",
            })
        else:
            foco.update({
                "nombre": values.get("nombre", "") or "ese proyecto",
                "descripcion": values.get("descripcion", ""),
            })
        preguntas = ai.generate_questions(
            db.get_profile(), db.get_all("experiencia"), db.get_all("skill"), foco=foco,
        )
        campo = "experiencia_id" if table == "experiencia" else "proyecto_id"
        for p in preguntas:
            db.insert("entrevista", {campo: new_id, "pregunta": p, "respuesta": ""})
        return RedirectResponse(
            f"/entrevista?{campo}={new_id}&ok=Secci%C3%B3n+creada.+Responde+las+preguntas+para+complementarla",
            status_code=303,
        )

    return RedirectResponse(f"/perfil?tab={tab}&ok=Secci%C3%B3n+actualizada", status_code=303)


@app.post("/seccion/{table}/{item_id}/eliminar")
def seccion_eliminar(table: str, item_id: int, tab: str = "personal"):
    if table in SECCIONES:
        if table == "experiencia":
            for m in db.get_all("marcador"):
                if m.get("cargo_id") == item_id:
                    db.delete("marcador", m["id"])
            for p in db.get_all("entrevista"):
                if p.get("experiencia_id") == item_id:
                    db.delete("entrevista", p["id"])
        elif table == "proyecto":
            for m in db.get_all("marcador"):
                if m.get("proyecto_id") == item_id:
                    db.delete("marcador", m["id"])
            for p in db.get_all("entrevista"):
                if p.get("proyecto_id") == item_id:
                    db.delete("entrevista", p["id"])
        db.delete(table, item_id)
    return RedirectResponse(f"/perfil?tab={tab}&ok=Elemento+eliminado", status_code=303)


# ------------------------------------------------------------ importar CV ----

PROFILE_KEYS = ["nombre", "email", "telefono", "ubicacion", "linkedin", "github", "web", "titulo", "resumen"]
IMPORT_MAP = [
    ("experiencias", "experiencia"), ("proyectos", "proyecto"), ("educacion", "educacion"),
    ("idiomas", "idioma"), ("certificaciones", "certificacion"), ("skills", "skill"),
]


def _import_counts() -> dict[str, int]:
    perfil = db.get_profile()
    return {
        "perfil": sum(1 for k in PROFILE_KEYS if str(perfil.get(k) or "").strip()),
        "experiencia": len(db.get_all("experiencia")),
        "educacion": len(db.get_all("educacion")),
        "idioma": len(db.get_all("idioma")),
        "certificacion": len(db.get_all("certificacion")),
        "skill": len(db.get_all("skill")),
    }


def _import_preview_extra() -> dict[str, Any]:
    counts = _import_counts()
    return {"existentes": counts, "tiene_datos": any(counts.values())}


def _import_item_key(table: str, item: dict[str, Any]) -> str:
    return str(item.get("cargo") or item.get("titulo") or item.get("nombre") or "").strip().lower()


def _import_item_values(table: str, item: dict[str, Any]) -> dict[str, Any]:
    spec = SECCIONES[table]
    values: dict[str, Any] = {}
    for f in spec["fields"]:
        if f in item:
            values[f] = item.get(f, "") or ""
    for f in spec["lists"]:
        values[f] = [str(x).strip() for x in (item.get(f) or []) if str(x).strip()]
    for f in spec.get("bools", []):
        if f in item:
            values[f] = 1 if item.get(f) else 0
    return values


def _importar_complementar(data: dict[str, Any]) -> None:
    """Mantiene lo existente, agrega lo nuevo y completa lo que falte."""
    perfil = data.get("profile") or {}
    actual = db.get_profile()
    merged = {
        k: (str(actual.get(k) or "").strip() or str(perfil.get(k) or "").strip())
        for k in PROFILE_KEYS
    }
    db.update_profile(merged)
    for src, table in IMPORT_MAP:
        spec = SECCIONES[table]
        by_key: dict[str, dict[str, Any]] = {}
        for row in db.get_all(table):
            key = _import_item_key(table, row)
            if key and key not in by_key:
                by_key[key] = row
        for item in data.get(src) or []:
            key = _import_item_key(table, item)
            if not key:
                continue
            values = _import_item_values(table, item)
            if key in by_key:
                existing = by_key[key]
                update: dict[str, Any] = {}
                for f in spec["fields"]:
                    if (
                        f in values
                        and not str(existing.get(f) or "").strip()
                        and str(values[f]).strip()
                    ):
                        update[f] = values[f]
                for f in spec["lists"]:
                    cur = [str(x) for x in (existing.get(f) or [])]
                    seen = {x.strip().casefold() for x in cur}
                    nuevos = [x for x in values[f] if x.casefold() not in seen]
                    if nuevos:
                        update[f] = cur + nuevos
                for f in spec.get("bools", []):
                    if values.get(f) and not existing.get(f):
                        update[f] = 1
                if update:
                    db.update(table, existing["id"], update)
                    by_key[key] = db.get_one(table, existing["id"]) or existing
            else:
                values["orden"] = len(db.get_all(table)) + 1
                new_id = db.insert(table, values)
                by_key[key] = db.get_one(table, new_id) or {"id": new_id}


def _importar_reemplazar(data: dict[str, Any]) -> None:
    """Sustituye solo las secciones que el CV importado trae con datos."""
    perfil = data.get("profile") or {}
    actual = db.get_profile()
    nuevo_perfil = {}
    for k in PROFILE_KEYS:
        pv = str(perfil.get(k) or "").strip()
        nuevo_perfil[k] = pv or str(actual.get(k) or "").strip()
    db.update_profile(nuevo_perfil)
    for src, table in IMPORT_MAP:
        items = [it for it in (data.get(src) or []) if _import_item_key(table, it)]
        if not items:
            # El CV no trae esta sección: se conserva la que ya había.
            continue
        if table == "experiencia":
            old_ids = {row["id"] for row in db.get_all("experiencia")}
            for m in db.get_all("marcador"):
                if m.get("cargo_id") in old_ids:
                    db.delete("marcador", m["id"])
            for p in db.get_all("entrevista"):
                if p.get("experiencia_id") in old_ids:
                    db.delete("entrevista", p["id"])
        elif table == "proyecto":
            old_ids = {row["id"] for row in db.get_all("proyecto")}
            for m in db.get_all("marcador"):
                if m.get("proyecto_id") in old_ids:
                    db.delete("marcador", m["id"])
            for p in db.get_all("entrevista"):
                if p.get("proyecto_id") in old_ids:
                    db.delete("entrevista", p["id"])
        for row in db.get_all(table):
            db.delete(table, row["id"])
        for i, item in enumerate(items, start=1):
            values = _import_item_values(table, item)
            values["orden"] = i
            db.insert(table, values)


@app.get("/importar", response_class=HTMLResponse)
def importar(request: Request, ok: str = "", error: str = ""):
    return templates.TemplateResponse(request, "importar.html", ctx(
        request, active="importar", resultado=None, pendientes=_pendientes(), ok=ok, error=error))


@app.get("/importar/{import_id}", response_class=HTMLResponse)
def importar_ver(request: Request, import_id: str):
    fila = db.get_one("importacion", import_id)
    if not fila:
        return RedirectResponse("/importar?error=Vista+previa+no+encontrada", status_code=303)
    try:
        data = json.loads(fila["data"])
    except (ValueError, TypeError):
        return RedirectResponse("/importar?error=Vista+previa+da%C3%B1ada", status_code=303)
    return templates.TemplateResponse(request, "importar.html", ctx(
        request, active="importar", resultado=data, import_id=import_id,
        metodo=data.get("metodo", "reglas"), pendientes=_pendientes(),
        **_import_preview_extra()))


@app.post("/importar", response_class=HTMLResponse)
async def importar_archivo(request: Request, archivo: UploadFile = File(...)):
    suffix = Path(archivo.filename or "").suffix.lower()
    if suffix not in {".txt", ".md", ".docx", ".pdf"}:
        return templates.TemplateResponse(request, "importar.html", ctx(
            request, active="importar", resultado=None, pendientes=_pendientes(),
            error="Formato no soportado. Usa .txt, .docx o .pdf."))
    dest = UPLOADS_DIR / f"{uuid.uuid4().hex}{suffix}"
    dest.write_bytes(await archivo.read())
    try:
        texto = parsers.extract_text(dest)
    except Exception as exc:
        return templates.TemplateResponse(request, "importar.html", ctx(
            request, active="importar", resultado=None, pendientes=_pendientes(),
            error=f"No se pudo importar: {exc}"))

    motor = ai.resolve_provider()
    data = None
    if motor and motor["id"] != "none":
        try:
            data = parsers.parse_cv_ai(texto)
        except Exception:
            data = None
    if data is None:
        data = parsers.parse_cv(texto)

    import_id = uuid.uuid4().hex
    db.insert("importacion", {"id": import_id, "data": json.dumps(data, ensure_ascii=False)})
    return templates.TemplateResponse(request, "importar.html", ctx(
        request, active="importar", resultado=data, import_id=import_id,
        metodo=data.get("metodo", "reglas"), pendientes=_pendientes(),
        **_import_preview_extra()))


@app.post("/importar/{import_id}/aplicar")
def importar_aplicar(import_id: str, modo: str = Form("complementar")):
    fila = db.get_one("importacion", import_id)
    if not fila:
        return RedirectResponse("/importar?error=La+vista+previa+ya+no+existe", status_code=303)
    try:
        data = json.loads(fila["data"])
    except (ValueError, TypeError):
        db.delete("importacion", import_id)
        return RedirectResponse("/importar?error=Vista+previa+da%C3%B1ada", status_code=303)
    if modo == "reemplazar":
        _importar_reemplazar(data)
        msg = "CV+importado+en+modo+reemplazo"
    else:
        _importar_complementar(data)
        msg = "CV+importado+en+modo+complemento"
    db.delete("importacion", import_id)
    return RedirectResponse(f"/perfil?ok={msg}.+Rev%C3%ADsalo+y+af%C3%ADnalo", status_code=303)


@app.post("/importar/{import_id}/descartar")
def importar_descartar(import_id: str):
    db.delete("importacion", import_id)
    return RedirectResponse("/importar?ok=Vista+previa+descartada", status_code=303)


# ---------------------------------------------------------------- postulaciones ----

@app.get("/postulaciones", response_class=HTMLResponse)
def postulaciones(request: Request, ok: str = ""):
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")
    return templates.TemplateResponse(request, "postulaciones.html", ctx(
        request, active="postulaciones", ofertas=ofertas,
        ofertas_opt=_ofertas_opciones(), ok=ok))


@app.get("/postulaciones/nueva", response_class=HTMLResponse)
def oferta_nueva(request: Request):
    return templates.TemplateResponse(request, "oferta_form.html", ctx(
        request, active="postulaciones", oferta=None, parsed=None))


@app.post("/api/parsear")
async def api_parsear(request: Request):
    body = await request.json()
    result = ai.parse_job(str(body.get("texto", "")), str(body.get("url", "")))
    return JSONResponse(result)


@app.post("/api/afinar")
async def api_afinar(request: Request):
    body = await request.json()
    result = ai.improve_bullet(str(body.get("texto", "")), str(body.get("contexto", "")))
    return JSONResponse(result)


OFERTA_FIELDS = [
    "titulo", "empresa", "url", "fecha_publicacion", "detalle", "salario_publicado",
    "salario_candidato", "modalidad", "lugar_pais", "estado", "notas", "cv_idioma",
]


def _oferta_values(form: Any) -> dict[str, Any]:
    values: dict[str, Any] = {f: str(form.get(f, "")) for f in OFERTA_FIELDS}
    values["requisitos"] = lines(form.get("requisitos", ""))
    values["idiomas"] = lines(form.get("idiomas", ""))
    values["paises_admitidos"] = lines(form.get("paises_admitidos", ""))
    return values


@app.post("/postulaciones/guardar")
async def oferta_guardar(request: Request):
    form = await request.form()
    values = _oferta_values(form)
    item_id = str(form.get("id", "")).strip()
    if item_id.isdigit():
        db.update("oferta", int(item_id), values)
        dest = int(item_id)
    else:
        values["estado"] = values["estado"] or "Nueva"
        dest = db.insert("oferta", values)
    return RedirectResponse(f"/postulaciones/{dest}?ok=Oferta+guardada", status_code=303)


def _preview_recomendaciones(
    generated: dict[str, Any], analisis: dict[str, Any], profile: dict[str, Any],
    oferta: dict[str, Any], lang: str, con_ia: bool,
) -> dict[str, Any]:
    """Resumen legible de cómo el generador mostrará la información para la oferta."""
    keywords = set(generated.get("keywords") or [])
    experiencias = []
    for e in generated.get("experiencia", []):
        logros = [{
            "texto": b,
            "destacado": cvlib._relevance(b, keywords) > 0,
        } for b in e.get("logros", [])]
        experiencias.append({
            "titulo": e.get("titulo", ""),
            "empresa": e.get("empresa", ""),
            "logros": logros,
            "relevantes": sum(1 for x in logros if x["destacado"]),
        })
    skills = [{
        "nombre": s,
        "destacada": cvlib._relevance(s, keywords) > 0,
    } for s in generated.get("skills", [])]
    proyectos = [{
        "nombre": p.get("nombre", ""),
        "destacado": bool(p.get("destacado")),
        "logros": len(p.get("logros", []) or []),
    } for p in generated.get("proyectos", [])]
    resumen = analisis.get("resumen_sugerido") or profile.get("resumen", "")
    return {
        "idioma": lang,
        "metodo": "IA" if con_ia else "reglas",
        "resumen_sugerido": resumen,
        "palabras_clave": sorted(keywords)[:30],
        "experiencias": experiencias,
        "skills": skills,
        "proyectos": proyectos,
        "consejos": list(analisis.get("consejos") or []),
        "faltantes": list(analisis.get("faltantes") or []),
        "coincidencias": list(analisis.get("coincidencias") or []),
        "oferta_label": _oferta_label(oferta),
    }


def _generar_cv_oferta(
    item_id: int, escribir_archivos: bool = True, crear_version: bool = True,
) -> dict[str, Any] | None:
    oferta = db.get_one("oferta", item_id)
    if not oferta:
        return None
    perfil = db.get_profile()
    exps = [dict(e) for e in db.get_all("experiencia")]
    proys = [dict(p) for p in db.get_all("proyecto")]
    skills = [dict(s) for s in db.get_all("skill")]

    lang = oferta.get("cv_idioma") or ai.detect_language(
        " ".join([oferta.get("titulo", ""), oferta.get("detalle", "")]))
    motor = ai.resolve_provider()
    con_ia = bool(motor and motor["id"] != "none")

    # Los marcadores aceptados (globales o de esta oferta) entran como datos literales.
    marcadores = [
        m for m in db.get_all("marcador", "id DESC")
        if m.get("aceptado") and (not m.get("oferta_id") or m["oferta_id"] == item_id)
    ]

    def add_skill(nombre: str) -> None:
        if not any(
            str(s.get("nombre", "")).strip().casefold() == nombre.strip().casefold()
            for s in skills
        ):
            skills.append({"nombre": nombre, "categoria": "Marcador", "nivel": ""})

    extra_titles = {
        "es": "Competencias adicionales", "en": "Additional Highlights",
        "pt": "Competências adicionais", "fr": "Compétences complémentaires",
        "de": "Zusätzliche Kompetenzen",
    }
    extra_exp: dict[str, Any] | None = None

    for m in marcadores:
        texto = str(m.get("texto", "")).strip()
        if not texto:
            continue
        proy = next((p for p in proys if p["id"] == m.get("proyecto_id")), None)
        if proy is not None:
            proy.setdefault("logros", [])
            proy.setdefault("skills", [])
            if m.get("tipo") == "skill":
                _append_unique(proy["skills"], texto)
                add_skill(texto)
            else:
                _append_unique(proy["logros"], texto)
            continue
        exp = next((
            e for e in exps
            if e["id"] in (m.get("cargo_id"), m.get("experiencia_id"))
        ), None)
        if exp is not None:
            exp.setdefault("logros", [])
            exp.setdefault("skills", [])
            if m.get("tipo") == "skill":
                add_skill(texto)
                _append_unique(exp["skills"], texto)
            else:
                _append_unique(exp["logros"], texto)
            continue
        # Marcador general / "algo más que quieras compartir".
        if m.get("tipo") == "skill":
            add_skill(texto)
        else:
            if extra_exp is None:
                extra_exp = {
                    "id": -1, "cargo": extra_titles.get(lang, extra_titles["en"]),
                    "empresa": "", "ubicacion": "", "modalidad": "",
                    "fecha_inicio": "", "fecha_fin": "", "actual": 0,
                    "logros": [], "skills": [],
                }
                exps.append(extra_exp)
            _append_unique(extra_exp["logros"], texto)

    analisis = ai.analyze_match(perfil, exps, oferta, skills, proyectos=proys)
    tailored = ai.tailor_cv(perfil, exps, skills, oferta) if con_ia else None
    generated = cvlib.build_cv(
        perfil, exps, db.get_all("educacion"), db.get_all("idioma"),
        db.get_all("certificacion"), skills, oferta, lang, tailored, proyectos=proys,
    )
    recomendaciones = _preview_recomendaciones(
        generated, analisis, perfil, oferta, lang, con_ia)

    preview_id = db.insert("oferta_preview", {
        "oferta_id": item_id,
        "idioma": lang,
        "metodo": "IA" if con_ia else "reglas",
        "compatibilidad": analisis.get("score", 0),
        "datos": json.dumps(generated, ensure_ascii=False),
        "recomendaciones": json.dumps(recomendaciones, ensure_ascii=False),
    })

    update: dict[str, Any] = {
        "compatibilidad": analisis.get("score", 0),
        "analisis": analisis,
    }
    if escribir_archivos:
        base = CV_DIR / str(item_id)
        (base.with_suffix(".txt")).write_text(cvlib.to_text(generated), encoding="utf-8")
        (base.with_suffix(".md")).write_text(cvlib.to_markdown(generated), encoding="utf-8")
        (base.with_suffix(".html")).write_text(cvlib.to_html(generated), encoding="utf-8")
        try:
            cvlib.to_docx(generated, base.with_suffix(".docx"))
        except Exception:
            pass
        rel = str(base.relative_to(BASE_DIR)).replace("\\", "/")
        update["cv_path"] = rel
        update["cv_idioma"] = lang
    db.update("oferta", item_id, update)

    if crear_version:
        num = len([v for v in db.get_all("cv_version", "id DESC") if v["oferta_id"] == item_id]) + 1
        db.insert("cv_version", {
            "oferta_id": item_id,
            "idioma": lang,
            "metodo": "IA" if con_ia else "reglas",
            "compatibilidad": analisis.get("score", 0),
            "marca": f"v{num}" + (" · con marcadores" if marcadores else ""),
            "datos": json.dumps(generated, ensure_ascii=False),
        })
    return {
        "preview_id": preview_id, "lang": lang, "generated": generated,
        "analisis": analisis, "recomendaciones": recomendaciones, "con_ia": con_ia,
    }


@app.get("/postulaciones/{item_id}", response_class=HTMLResponse)
def oferta_detalle(request: Request, item_id: int, ok: str = ""):
    oferta = db.get_one("oferta", item_id)
    if not oferta:
        return RedirectResponse("/postulaciones", status_code=303)
    analisis = oferta.get("analisis") or {}
    cv_path = oferta.get("cv_path", "")
    cv_texto = ""
    if cv_path and (BASE_DIR / cv_path).with_suffix(".txt").exists():
        cv_texto = (BASE_DIR / cv_path).with_suffix(".txt").read_text(encoding="utf-8")
    previews = [p for p in db.get_all("oferta_preview", "id DESC") if p.get("oferta_id") == item_id]
    preview = previews[0] if previews else None
    preview_texto = cvlib.to_text(preview["datos"]) if preview and preview.get("datos") else ""
    preguntas_oferta = [
        p for p in db.get_all("entrevista", "id DESC")
        if p.get("oferta_id") == item_id and not p.get("experiencia_id") and not p.get("proyecto_id")
    ]
    respondidas_oferta = sum(1 for p in preguntas_oferta if str(p.get("respuesta") or "").strip())
    marcadores_oferta = sum(1 for m in db.get_all("marcador") if m.get("oferta_id") == item_id)
    return templates.TemplateResponse(request, "oferta_detail.html", ctx(
        request, active="postulaciones", oferta=oferta, analisis=analisis,
        cv_texto=cv_texto, cv_path=cv_path, preview=preview, preview_texto=preview_texto,
        preguntas_oferta=len(preguntas_oferta), respondidas_oferta=respondidas_oferta,
        marcadores_oferta=marcadores_oferta, ok=ok))


@app.get("/postulaciones/{item_id}/editar", response_class=HTMLResponse)
def oferta_editar(request: Request, item_id: int):
    oferta = db.get_one("oferta", item_id)
    if not oferta:
        return RedirectResponse("/postulaciones", status_code=303)
    return templates.TemplateResponse(request, "oferta_form.html", ctx(
        request, active="postulaciones", oferta=oferta, parsed=None))


@app.post("/postulaciones/{item_id}/eliminar")
def oferta_eliminar(item_id: int):
    oferta = db.get_one("oferta", item_id)
    if oferta and oferta.get("cv_path"):
        for fmt in ("txt", "md", "html", "docx"):
            p = (BASE_DIR / oferta["cv_path"]).with_suffix("." + fmt)
            if p.exists():
                p.unlink()
    for v in db.get_all("cv_version"):
        if v.get("oferta_id") == item_id:
            db.delete("cv_version", v["id"])
    for pv in db.get_all("oferta_preview"):
        if pv.get("oferta_id") == item_id:
            for fmt in ("txt", "md", "html", "docx"):
                p = CV_DIR / f"p{pv['id']}.{fmt}"
                if p.exists():
                    p.unlink()
            db.delete("oferta_preview", pv["id"])
    for m in db.get_all("marcador"):
        if m.get("oferta_id") == item_id:
            db.delete("marcador", m["id"])
    for p in db.get_all("entrevista"):
        if p.get("oferta_id") == item_id:
            db.delete("entrevista", p["id"])
    db.delete("oferta", item_id)
    return RedirectResponse("/postulaciones?ok=Oferta+eliminada", status_code=303)


@app.post("/postulaciones/{item_id}/analizar")
def oferta_analizar(item_id: int):
    if not db.get_one("oferta", item_id):
        return RedirectResponse("/postulaciones", status_code=303)
    _generar_cv_oferta(item_id, escribir_archivos=True, crear_version=True)
    return RedirectResponse(f"/postulaciones/{item_id}?ok=An%C3%A1lisis+y+CV+generados", status_code=303)


@app.post("/postulaciones/{item_id}/preview")
def oferta_preview(item_id: int):
    if not db.get_one("oferta", item_id):
        return RedirectResponse("/postulaciones", status_code=303)
    _generar_cv_oferta(item_id, escribir_archivos=False, crear_version=False)
    return RedirectResponse(
        f"/postulaciones/{item_id}?ok=CV+de+prueba+guardado#preview", status_code=303)


@app.get("/postulaciones/{item_id}/preview/{preview_id}/cv/{fmt}")
def preview_cv(item_id: int, preview_id: int, fmt: str):
    preview = db.get_one("oferta_preview", preview_id)
    if not preview or preview["oferta_id"] != item_id or fmt not in ("txt", "md", "html", "docx"):
        return PlainTextResponse("CV de prueba no disponible", status_code=404)
    generado = preview["datos"]
    base = CV_DIR / f"p{preview_id}"
    media = {
        "txt": "text/plain; charset=utf-8", "md": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }[fmt]
    if fmt == "txt":
        base.with_suffix(".txt").write_text(cvlib.to_text(generado), encoding="utf-8")
    elif fmt == "md":
        base.with_suffix(".md").write_text(cvlib.to_markdown(generado), encoding="utf-8")
    elif fmt == "html":
        base.with_suffix(".html").write_text(cvlib.to_html(generado), encoding="utf-8")
    else:
        cvlib.to_docx(generado, base.with_suffix(".docx"))
    path = base.with_suffix("." + fmt)
    if fmt == "html":
        return HTMLResponse(path.read_text(encoding="utf-8"))
    return FileResponse(path, media_type=media, filename=f"CV_prueba_{item_id}_{preview_id}.{fmt}")


@app.get("/postulaciones/{item_id}/cv/{fmt}")
def oferta_cv(item_id: int, fmt: str):
    oferta = db.get_one("oferta", item_id)
    if not oferta or not oferta.get("cv_path"):
        return PlainTextResponse("CV no generado", status_code=404)
    path = (BASE_DIR / oferta["cv_path"]).with_suffix("." + fmt)
    if not path.exists():
        return PlainTextResponse("Formato no disponible", status_code=404)
    media = {
        "txt": "text/plain; charset=utf-8", "md": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }.get(fmt, "application/octet-stream")
    name = f"CV_{item_id}.{fmt}"
    if fmt == "html":
        return HTMLResponse(path.read_text(encoding="utf-8"))
    return FileResponse(path, media_type=media, filename=name)


# -------------------------------------------------- versiones del CV ----

@app.get("/postulaciones/{item_id}/versiones", response_class=HTMLResponse)
def versiones(request: Request, item_id: int, ok: str = "", error: str = ""):
    oferta = db.get_one("oferta", item_id)
    if not oferta:
        return RedirectResponse("/postulaciones", status_code=303)
    historial = [v for v in db.get_all("cv_version", "id DESC") if v["oferta_id"] == item_id]
    return templates.TemplateResponse(request, "versiones.html", ctx(
        request, active="postulaciones", oferta=oferta, versiones=historial, ok=ok, error=error))


@app.get("/postulaciones/{item_id}/versiones/{version_id}/cv/{fmt}")
def version_cv(item_id: int, version_id: int, fmt: str):
    version = db.get_one("cv_version", version_id)
    if not version or version["oferta_id"] != item_id or fmt not in ("txt", "md", "html", "docx"):
        return PlainTextResponse("Versión no disponible", status_code=404)
    generado = json.loads(version["datos"])
    base = CV_DIR / f"v{version_id}"
    media = {
        "txt": "text/plain; charset=utf-8", "md": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }[fmt]
    if fmt == "txt":
        base.with_suffix(".txt").write_text(cvlib.to_text(generado), encoding="utf-8")
    elif fmt == "md":
        base.with_suffix(".md").write_text(cvlib.to_markdown(generado), encoding="utf-8")
    elif fmt == "html":
        base.with_suffix(".html").write_text(cvlib.to_html(generado), encoding="utf-8")
    else:
        cvlib.to_docx(generado, base.with_suffix(".docx"))
    path = base.with_suffix("." + fmt)
    if fmt == "html":
        return HTMLResponse(path.read_text(encoding="utf-8"))
    return FileResponse(path, media_type=media, filename=f"CV_{item_id}_{version['marca']}.{fmt}")


@app.post("/postulaciones/{item_id}/versiones/{version_id}/restaurar")
def version_restaurar(item_id: int, version_id: int):
    version = db.get_one("cv_version", version_id)
    if not version or version["oferta_id"] != item_id:
        return RedirectResponse(f"/postulaciones/{item_id}/versiones", status_code=303)
    generado = json.loads(version["datos"])
    base = CV_DIR / str(item_id)
    base.with_suffix(".txt").write_text(cvlib.to_text(generado), encoding="utf-8")
    base.with_suffix(".md").write_text(cvlib.to_markdown(generado), encoding="utf-8")
    base.with_suffix(".html").write_text(cvlib.to_html(generado), encoding="utf-8")
    try:
        cvlib.to_docx(generado, base.with_suffix(".docx"))
    except Exception:
        pass
    rel = str(base.relative_to(BASE_DIR)).replace("\\", "/")
    db.update("oferta", item_id, {
        "cv_path": rel, "cv_idioma": version["idioma"],
        "compatibilidad": version["compatibilidad"],
    })
    return RedirectResponse(f"/postulaciones/{item_id}?ok=Versi%C3%B3n+restaurada", status_code=303)


@app.post("/postulaciones/{item_id}/versiones/{version_id}/eliminar")
def version_eliminar(item_id: int, version_id: int):
    db.delete("cv_version", version_id)
    for fmt in ("txt", "md", "html", "docx"):
        p = CV_DIR / f"v{version_id}.{fmt}"
        if p.exists():
            p.unlink()
    return RedirectResponse(f"/postulaciones/{item_id}/versiones?ok=Versi%C3%B3n+eliminada", status_code=303)


# ------------------------------------------------------------- entrevista ----

_QUESTION_STOP = {
    "que", "con", "para", "por", "como", "cual", "cuales", "sobre", "entre", "desde",
    "hasta", "donde", "cuando", "tu", "tus", "su", "sus", "un", "una", "unos", "unas",
    "el", "la", "los", "las", "de", "del", "al", "en", "y", "o", "a", "es", "son",
    "fue", "has", "hay", "haz", "hazte", "mas", "más", "lo", "le", "se", "si", "te",
    "me", "nos", "the", "and", "for", "with", "your", "you", "are", "this", "that",
    "of", "to", "in", "on",
}


def _q_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-záéíóúñü0-9+#]+", str(text).lower())
    return {w for w in words if len(w) > 2 and w not in _QUESTION_STOP}


def _similitud_preguntas(a: str, b: str) -> float:
    ta, tb = _q_tokens(a), _q_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if not inter:
        return 0.0
    jaccard = inter / len(ta | tb)
    contencion = inter / min(len(ta), len(tb))
    return 0.45 * jaccard + 0.55 * contencion


def _entrevista_redir(
    oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0,
    ok: str = "", error: str = "", general: int = 0,
) -> RedirectResponse:
    params: dict[str, Any] = {}
    if oferta_id:
        params["oferta_id"] = oferta_id
    if experiencia_id:
        params["experiencia_id"] = experiencia_id
    if proyecto_id:
        params["proyecto_id"] = proyecto_id
    if general:
        params["general"] = 1
    if ok:
        params["ok"] = ok
    if error:
        params["error"] = error
    dest = "/entrevista" + (f"?{urlencode(params)}" if params else "")
    return RedirectResponse(dest, status_code=303)


def _safe_volver(volver: str, default: str = "/entrevista") -> str:
    value = str(volver or "").strip()
    if not value.startswith("/") or value.startswith("//") or "\r" in value or "\n" in value:
        return default
    return value


def _redirect_volver(volver: str, ok: str = "", error: str = "") -> RedirectResponse:
    dest = _safe_volver(volver)
    params: dict[str, Any] = {}
    if ok:
        params["ok"] = ok
    if error:
        params["error"] = error
    if params:
        dest += ("&" if "?" in dest else "?") + urlencode(params)
    return RedirectResponse(dest, status_code=303)


def _preguntas_filtradas(
    oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0, general: int = 0,
) -> list[dict[str, Any]]:
    preguntas = db.get_all("entrevista", "id DESC")
    if experiencia_id:
        return [p for p in preguntas if p.get("experiencia_id") == experiencia_id]
    if proyecto_id:
        return [p for p in preguntas if p.get("proyecto_id") == proyecto_id]
    if general:
        return [
            p for p in preguntas
            if not p.get("oferta_id") and not p.get("experiencia_id") and not p.get("proyecto_id")
        ]
    if oferta_id:
        return [
            p for p in preguntas
            if p.get("oferta_id") == oferta_id
            and not p.get("experiencia_id") and not p.get("proyecto_id")
        ]
    return preguntas


def _marcadores_filtrados(
    oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0, general: int = 0,
) -> list[dict[str, Any]]:
    marcadores = db.get_all("marcador", "id DESC")
    if experiencia_id:
        return [m for m in marcadores if m.get("cargo_id") == experiencia_id]
    if proyecto_id:
        return [m for m in marcadores if m.get("proyecto_id") == proyecto_id]
    if general:
        return [
            m for m in marcadores
            if not m.get("oferta_id") and not m.get("cargo_id") and not m.get("proyecto_id")
        ]
    if oferta_id:
        return [m for m in marcadores if m.get("oferta_id") == oferta_id]
    return marcadores


def _origen_pregunta(
    p: dict[str, Any], ofertas_map: dict[int, str],
    exps_map: dict[int, str], proys_map: dict[int, str],
) -> str:
    if p.get("oferta_id") and p["oferta_id"] in ofertas_map:
        return f"Oferta: {ofertas_map[p['oferta_id']]}"
    if p.get("experiencia_id") and p["experiencia_id"] in exps_map:
        return f"Experiencia: {exps_map[p['experiencia_id']]}"
    if p.get("proyecto_id") and p["proyecto_id"] in proys_map:
        return f"Proyecto: {proys_map[p['proyecto_id']]}"
    return "General"


def _similares_mapa(
    preguntas: list[dict[str, Any]], todas: list[dict[str, Any]],
    ofertas_map: dict[int, str], exps_map: dict[int, str], proys_map: dict[int, str],
) -> dict[int, list[dict[str, Any]]]:
    respondidas = [p for p in todas if str(p.get("respuesta") or "").strip()]
    out: dict[int, list[dict[str, Any]]] = {}
    for p in preguntas:
        candidatos: list[tuple[float, dict[str, Any]]] = []
        for r in respondidas:
            if r.get("id") == p.get("id"):
                continue
            score = _similitud_preguntas(str(p.get("pregunta", "")), str(r.get("pregunta", "")))
            if score >= 0.52:
                candidatos.append((score, r))
        candidatos.sort(key=lambda x: (-x[0], -(x[1].get("id") or 0)))
        out[p["id"]] = [{
            "pregunta": r.get("pregunta", ""),
            "respuesta": r.get("respuesta", ""),
            "origen": _origen_pregunta(r, ofertas_map, exps_map, proys_map),
            "percent": int(round(score * 100)),
        } for score, r in candidatos[:2]]
    return out


def _stats_entrevista(
    experiencias: list[dict[str, Any]], proyectos: list[dict[str, Any]],
    ofertas: list[dict[str, Any]],
) -> dict[str, dict[Any, dict[str, int]]]:
    def blank() -> dict[str, int]:
        return {"preguntas": 0, "respondidas": 0, "marcadores": 0}
    stats: dict[str, dict[Any, dict[str, int]]] = {
        "experiencia": {e["id"]: blank() for e in experiencias},
        "proyecto": {p["id"]: blank() for p in proyectos},
        "oferta": {o["id"]: blank() for o in ofertas},
        "general": {"": blank()},
    }
    for p in db.get_all("entrevista"):
        target = None
        if p.get("experiencia_id") in stats["experiencia"]:
            target = stats["experiencia"][p["experiencia_id"]]
        elif p.get("proyecto_id") in stats["proyecto"]:
            target = stats["proyecto"][p["proyecto_id"]]
        elif p.get("oferta_id") in stats["oferta"]:
            target = stats["oferta"][p["oferta_id"]]
        elif not p.get("oferta_id") and not p.get("experiencia_id") and not p.get("proyecto_id"):
            target = stats["general"][""]
        if target is not None:
            target["preguntas"] += 1
            if str(p.get("respuesta") or "").strip():
                target["respondidas"] += 1
    for m in db.get_all("marcador"):
        if m.get("cargo_id") in stats["experiencia"]:
            stats["experiencia"][m["cargo_id"]]["marcadores"] += 1
        if m.get("proyecto_id") in stats["proyecto"]:
            stats["proyecto"][m["proyecto_id"]]["marcadores"] += 1
        if m.get("oferta_id") in stats["oferta"]:
            stats["oferta"][m["oferta_id"]]["marcadores"] += 1
        if not m.get("oferta_id") and not m.get("cargo_id") and not m.get("proyecto_id"):
            stats["general"][""]["marcadores"] += 1
    return stats


@app.get("/entrevista", response_class=HTMLResponse)
def entrevista(
    request: Request, oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0,
    general: int = 0, ok: str = "", error: str = "",
):
    oferta = db.get_one("oferta", oferta_id) if oferta_id else None
    experiencia = db.get_one("experiencia", experiencia_id) if experiencia_id else None
    proyecto = db.get_one("proyecto", proyecto_id) if proyecto_id else None
    if experiencia or proyecto or oferta:
        general = 0
    preguntas = _preguntas_filtradas(oferta_id, experiencia_id, proyecto_id, general)
    marcadores = _marcadores_filtrados(oferta_id, experiencia_id, proyecto_id, general)
    experiencias = db.get_all("experiencia")
    proyectos = db.get_all("proyecto")
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")
    ofertas_opt = _ofertas_opciones()
    ofertas_map = {o["id"]: o["label"] for o in ofertas_opt}
    exps_map = {e["id"]: (e.get("cargo") or f"Experiencia {e['id']}") for e in experiencias}
    proys_map = {p["id"]: (p.get("nombre") or f"Proyecto {p['id']}") for p in proyectos}
    foco_nombre = ""
    if experiencia:
        foco_nombre = experiencia.get("cargo", "") + (f" · {experiencia.get('empresa')}" if experiencia.get("empresa") else "")
    elif proyecto:
        foco_nombre = proyecto.get("nombre", "") or "Proyecto personal"
    elif general:
        foco_nombre = "Algo más que quieras compartir"
    elif oferta:
        foco_nombre = _oferta_label(oferta)
    similares_map = _similares_mapa(
        preguntas, db.get_all("entrevista", "id DESC"), ofertas_map, exps_map, proys_map)
    return templates.TemplateResponse(request, "entrevista.html", ctx(
        request, active="entrevista", oferta=oferta, ofertas=ofertas,
        ofertas_opt=ofertas_opt, oferta_label=_oferta_label(oferta) if oferta else "",
        experiencia=experiencia, proyecto=proyecto, general=general, foco_nombre=foco_nombre,
        experiencias=experiencias, proyectos=proyectos,
        exps_map=exps_map, proys_map=proys_map,
        stats=_stats_entrevista(experiencias, proyectos, ofertas),
        preguntas=preguntas, similares_map=similares_map,
        marcadores=marcadores, ok=ok, error=error))


@app.post("/entrevista/generar")
async def entrevista_generar(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    general = 1 if str(form.get("general", "")) in ("1", "true", "on", "general") else 0
    oferta = db.get_one("oferta", oferta_id) if oferta_id else None
    experiencia = db.get_one("experiencia", experiencia_id) if experiencia_id else None
    proyecto = db.get_one("proyecto", proyecto_id) if proyecto_id else None
    if experiencia_id and not experiencia:
        return _entrevista_redir(error="Experiencia no encontrada")
    if proyecto_id and not proyecto:
        return _entrevista_redir(error="Proyecto no encontrado")
    if oferta_id and not oferta:
        return _entrevista_redir(error="Oferta no encontrada")
    if experiencia or proyecto or oferta:
        general = 0
    if not (experiencia or proyecto or oferta or general):
        return _entrevista_redir(error="Elige un foco para generar preguntas")
    perfil = db.get_profile()
    exps = db.get_all("experiencia")
    skills = db.get_all("skill")
    faltantes = []
    if oferta:
        analisis = oferta.get("analisis") or {}
        faltantes = analisis.get("faltantes") or []
    foco = None
    if experiencia:
        foco = {
            "tipo": "experiencia", "id": experiencia_id,
            "cargo": experiencia.get("cargo", ""), "empresa": experiencia.get("empresa", ""),
            "nombre": experiencia.get("cargo") or "ese trabajo",
            "descripcion": experiencia.get("descripcion", ""),
            "logros": experiencia.get("logros", []) or [],
            "skills": experiencia.get("skills", []) or [],
        }
    elif proyecto:
        foco = {
            "tipo": "proyecto", "id": proyecto_id,
            "nombre": proyecto.get("nombre") or "ese proyecto",
            "descripcion": proyecto.get("descripcion", ""),
            "logros": proyecto.get("logros", []) or [],
            "skills": proyecto.get("skills", []) or [],
        }
    elif general:
        foco = {"tipo": "general", "nombre": "algo más que quieras compartir"}
    # Reemplaza solo preguntas anteriores del mismo foco que sigan sin respuesta.
    for p in db.get_all("entrevista"):
        if experiencia_id:
            mismo_foco = p.get("experiencia_id") == experiencia_id
        elif proyecto_id:
            mismo_foco = p.get("proyecto_id") == proyecto_id
        elif general:
            mismo_foco = (
                not p.get("oferta_id") and not p.get("experiencia_id") and not p.get("proyecto_id")
            )
        else:
            mismo_foco = (
                p.get("oferta_id") == (oferta_id or None)
                and not p.get("experiencia_id") and not p.get("proyecto_id")
            )
        if mismo_foco and not str(p.get("respuesta", "")).strip():
            db.delete("entrevista", p["id"])
    preguntas = ai.generate_questions(perfil, exps, skills, oferta, faltantes, foco=foco)
    for p in preguntas:
        db.insert("entrevista", {
            "oferta_id": oferta_id or None,
            "experiencia_id": experiencia_id or None,
            "proyecto_id": proyecto_id or None,
            "pregunta": p, "respuesta": "",
        })
    return _entrevista_redir(
        oferta_id, experiencia_id, proyecto_id, ok="Preguntas generadas", general=general)


@app.post("/entrevista/guardar")
async def entrevista_guardar(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    general = 1 if str(form.get("general", "")) in ("1", "true", "on", "general") else 0
    for key, value in form.multi_items():
        if key.startswith("respuesta_"):
            pid = key.replace("respuesta_", "")
            if pid.isdigit():
                db.update("entrevista", int(pid), {"respuesta": str(value)})
    return _entrevista_redir(
        oferta_id, experiencia_id, proyecto_id, ok="Respuestas guardadas", general=general)


def _extraer_marcadores_foco(
    oferta_id: int, experiencia_id: int, proyecto_id: int, general: int = 0,
) -> int:
    preguntas = _preguntas_filtradas(oferta_id, experiencia_id, proyecto_id, general)
    respondidas = [p for p in preguntas if str(p.get("respuesta", "")).strip()]
    if not respondidas:
        raise ValueError("Responde al menos una pregunta para extraer marcadores")
    answers = [{
        "id": p["id"], "pregunta": p["pregunta"], "respuesta": p["respuesta"],
    } for p in respondidas]
    experiencias = db.get_all("experiencia")
    proyectos = db.get_all("proyecto")
    candidatos = ai.extract_markers(answers, experiencias, proyectos, experiencia_id, proyecto_id)
    textos_respuesta = " ".join(p["respuesta"].casefold() for p in respondidas)
    existentes = {str(m.get("texto", "")).casefold() for m in db.get_all("marcador")}
    guardados = 0
    for m in candidatos:
        texto = str(m.get("texto", "")).strip()
        evidencia = str(m.get("evidencia", "")).strip()
        if not texto or not evidencia:
            continue
        # Solo se aceptan marcadores literalmente presentes en lo que escribió el candidato.
        if texto.casefold() not in evidencia.casefold() or evidencia.casefold() not in textos_respuesta:
            continue
        if texto.casefold() in existentes:
            continue
        if experiencia_id:
            cargo_id, proy_id = experiencia_id, None
        elif proyecto_id:
            cargo_id, proy_id = None, proyecto_id
        elif oferta_id:
            cargo_id = m.get("cargo_id") or None
            proy_id = m.get("proyecto_id") or None
        else:
            cargo_id, proy_id = None, None
        entrevista_id = next((
            a["id"] for a in answers
            if evidencia.casefold() in str(a.get("respuesta", "")).casefold()
        ), respondidas[0]["id"])
        db.insert("marcador", {
            "entrevista_id": entrevista_id, "oferta_id": oferta_id or None,
            "texto": texto, "tipo": m.get("tipo", "logro"),
            "cargo_id": cargo_id, "proyecto_id": proy_id,
            "evidencia": evidencia, "aceptado": 1,
        })
        existentes.add(texto.casefold())
        guardados += 1
    return guardados


@app.post("/entrevista/extraer")
async def entrevista_extraer(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    general = 1 if str(form.get("general", "")) in ("1", "true", "on", "general") else 0
    # Guarda lo escrito aunque el usuario pulse «Extraer» sin pulsar antes «Guardar».
    for key, value in form.multi_items():
        if key.startswith("respuesta_"):
            pid = key.replace("respuesta_", "")
            if pid.isdigit():
                db.update("entrevista", int(pid), {"respuesta": str(value)})
    try:
        guardados = _extraer_marcadores_foco(oferta_id, experiencia_id, proyecto_id, general)
    except ValueError as exc:
        return _entrevista_redir(
            oferta_id, experiencia_id, proyecto_id, error=str(exc), general=general)
    return _entrevista_redir(
        oferta_id, experiencia_id, proyecto_id,
        ok=f"{guardados} marcadores extraídos", general=general)


@app.post("/entrevista/compartir")
async def entrevista_compartir(request: Request):
    form = await request.form()
    texto = str(form.get("texto", "")).strip()
    if not texto:
        return _entrevista_redir(general=1, error="Escribe algo para compartir")
    db.insert("entrevista", {
        "oferta_id": None, "experiencia_id": None, "proyecto_id": None,
        "pregunta": "Algo más que quieras compartir", "respuesta": texto,
    })
    if str(form.get("extraer", "")) in ("1", "true", "on"):
        try:
            guardados = _extraer_marcadores_foco(0, 0, 0, 1)
            return _entrevista_redir(
                general=1, ok=f"Respuesta guardada · {guardados} marcadores extraídos")
        except ValueError:
            pass
    return _entrevista_redir(general=1, ok="Respuesta guardada")


@app.post("/marcador/{item_id}/aceptar")
def marcador_aceptar(item_id: int, volver: str = Form("")):
    m = db.get_one("marcador", item_id)
    if m:
        db.update("marcador", item_id, {"aceptado": 0 if m.get("aceptado") else 1})
    return _redirect_volver(volver, ok="Marcador actualizado")


@app.post("/marcador/{item_id}/eliminar")
def marcador_eliminar(item_id: int, volver: str = Form("")):
    db.delete("marcador", item_id)
    return _redirect_volver(volver, ok="Marcador eliminado")


@app.post("/marcador/{item_id}/aplicar")
def marcador_aplicar(item_id: int, destino: str = Form("logro"), volver: str = Form("")):
    m = db.get_one("marcador", item_id)
    if not m:
        return _redirect_volver(volver, error="Marcador no encontrado")
    texto = str(m.get("texto", "")).strip()
    if not texto:
        return _redirect_volver(volver, error="Marcador vacío")
    destino = "skill" if destino == "skill" else "logro"
    table = "experiencia" if m.get("cargo_id") else ("proyecto" if m.get("proyecto_id") else "")
    if table:
        target_id = m.get("cargo_id") or m.get("proyecto_id")
        item = db.get_one(table, target_id)
        if item:
            field = "skills" if destino == "skill" else "logros"
            cur = [str(x) for x in (item.get(field) or [])]
            nombre = item.get("cargo") if table == "experiencia" else item.get("nombre")
            if _append_unique(cur, texto):
                db.update(table, target_id, {field: cur})
                return _redirect_volver(
                    volver, ok=f"Marcador añadido a {field} de {nombre or 'el elemento'}")
            return _redirect_volver(volver, ok="Ese marcador ya estaba añadido")
    if destino == "skill" or m.get("tipo") == "skill":
        existe = any(
            str(s.get("nombre", "")).strip().casefold() == texto.casefold()
            for s in db.get_all("skill")
        )
        if not existe:
            db.insert("skill", {
                "nombre": texto, "categoria": "Marcador", "nivel": "",
                "orden": len(db.get_all("skill")) + 1,
            })
            return _redirect_volver(volver, ok="Marcador añadido a habilidades")
        return _redirect_volver(volver, ok="Esa habilidad ya estaba en tu perfil")
    return _redirect_volver(
        volver,
        ok="Marcador general: se incluirá en «Competencias adicionales» del CV")


# ------------------------------------------------------------ modelos IA ----

# Los ajustes de IA viven en un solo lugar: Modelos IA (/conectar).
# Se conservan /config y /modelos-ia como redirecciones para enlaces antiguos.
@app.get("/config")
def config():
    return RedirectResponse("/conectar", status_code=303)


@app.post("/config/guardar")
async def config_guardar():
    return RedirectResponse("/conectar", status_code=303)


@app.get("/modelos-ia")
def modelos_ia():
    return RedirectResponse("/conectar", status_code=303)


@app.post("/api/probar-ia")
async def api_probar_ia():
    return JSONResponse(ai.test_provider())


@app.post("/api/modelos")
async def api_modelos(request: Request):
    body = await request.json()
    return JSONResponse(ai.list_models(
        str(body.get("id", "")), str(body.get("base_url", "")), str(body.get("api_key", ""))
    ))


@app.get("/conectar", response_class=HTMLResponse)
def conectar(request: Request, ok: str = "", error: str = ""):
    return templates.TemplateResponse(request, "conectar.html", ctx(
        request, active="conectar", opciones=ai.connect_options(),
        motores=ai.configured_engines(), ok=ok, error=error))


@app.post("/conectar/guardar")
async def conectar_guardar(request: Request):
    form = await request.form()
    ok, msg = ai.connect_engine({
        "id": form.get("motor_id", ""),
        "name": form.get("motor_nombre", ""),
        "style": form.get("motor_style", "openai"),
        "base_url": form.get("motor_base", ""),
        "model": form.get("motor_model", ""),
        "api_key": form.get("motor_key", ""),
    })
    suffix = "ok" if ok else "error"
    return RedirectResponse("/conectar?" + suffix + "=" + quote(msg), status_code=303)


@app.post("/conectar/reglas")
def conectar_reglas():
    ai.disable_ai()
    return RedirectResponse(
        "/conectar?ok=Modo+reglas+activado.+La+app+no+llamar%C3%A1+a+ning%C3%BAn+modelo",
        status_code=303)


@app.post("/conectar/{item_id}/activar")
def conectar_activar(item_id: str):
    if ai.activate_engine(item_id):
        return RedirectResponse("/conectar?ok=Motor+activado", status_code=303)
    return RedirectResponse("/conectar?error=Motor+no+encontrado", status_code=303)


@app.post("/conectar/{item_id}/desconectar")
def conectar_desconectar(item_id: str):
    ai.disconnect_engine(item_id)
    return RedirectResponse("/conectar?ok=Motor+desconectado", status_code=303)
