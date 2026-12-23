"""JobFinder — aplicación local para organizar experiencia, ofertas y CVs ATS."""
from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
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

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    ofertas = db.get_all("oferta", "fecha_captura DESC, id DESC")[:6]
    return templates.TemplateResponse(request, "dashboard.html", ctx(request, ofertas=ofertas, active="inicio"))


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
        request, active="perfil", resultado=None, pendientes=_pendientes(), ok=ok, error=error))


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
        request, active="perfil", resultado=data, import_id=import_id,
        metodo=data.get("metodo", "reglas"), pendientes=_pendientes(),
        **_import_preview_extra()))


@app.post("/importar", response_class=HTMLResponse)
async def importar_archivo(request: Request, archivo: UploadFile = File(...)):
    suffix = Path(archivo.filename or "").suffix.lower()
    if suffix not in {".txt", ".md", ".docx", ".pdf"}:
        return templates.TemplateResponse(request, "importar.html", ctx(
            request, active="perfil", resultado=None, pendientes=_pendientes(),
            error="Formato no soportado. Usa .txt, .docx o .pdf."))
    dest = UPLOADS_DIR / f"{uuid.uuid4().hex}{suffix}"
    dest.write_bytes(await archivo.read())
    try:
        texto = parsers.extract_text(dest)
    except Exception as exc:
        return templates.TemplateResponse(request, "importar.html", ctx(
            request, active="perfil", resultado=None, pendientes=_pendientes(),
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
        request, active="perfil", resultado=data, import_id=import_id,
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
        request, active="postulaciones", ofertas=ofertas, ok=ok))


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
    return templates.TemplateResponse(request, "oferta_detail.html", ctx(
        request, active="postulaciones", oferta=oferta, analisis=analisis,
        cv_texto=cv_texto, cv_path=cv_path, ok=ok))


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
    oferta = db.get_one("oferta", item_id)
    if not oferta:
        return RedirectResponse("/postulaciones", status_code=303)
    perfil = db.get_profile()
    exps = [dict(e) for e in db.get_all("experiencia")]
    proys = [dict(p) for p in db.get_all("proyecto")]
    skills = [dict(s) for s in db.get_all("skill")]

    # Los marcadores aceptados (globales o de esta oferta) entran como datos literales.
    marcadores = [
        m for m in db.get_all("marcador", "id DESC")
        if m.get("aceptado") and (not m.get("oferta_id") or m["oferta_id"] == item_id)
    ]
    for m in marcadores:
        texto = m["texto"]
        proy = next((p for p in proys if p["id"] == m.get("proyecto_id")), None)
        if proy is not None:
            if m.get("tipo") == "skill":
                proy.setdefault("skills", []).append(texto)
                skills.append({"nombre": texto, "categoria": "Marcador", "nivel": ""})
            else:
                proy.setdefault("logros", []).append(texto)
            continue
        exp = next((
            e for e in exps
            if e["id"] in (m.get("cargo_id"), m.get("experiencia_id"))
        ), None)
        if m.get("tipo") == "skill":
            skills.append({"nombre": texto, "categoria": "Marcador", "nivel": ""})
            if exp is not None:
                exp.setdefault("skills", []).append(texto)
            continue
        if exp is None and exps:
            exp = exps[0]
        if exp is None:
            exp = {"id": 0, "cargo": "Competencias adicionales", "logros": [], "skills": []}
            exps.append(exp)
        exp.setdefault("logros", []).append(texto)

    analisis = ai.analyze_match(perfil, exps, oferta, skills, proyectos=proys)

    lang = oferta.get("cv_idioma") or ai.detect_language(
        " ".join([oferta.get("titulo", ""), oferta.get("detalle", "")]))
    motor = ai.resolve_provider()
    con_ia = bool(motor and motor["id"] != "none")
    tailored = ai.tailor_cv(perfil, exps, skills, oferta) if con_ia else None
    generated = cvlib.build_cv(
        perfil, exps, db.get_all("educacion"), db.get_all("idioma"),
        db.get_all("certificacion"), skills, oferta, lang, tailored, proyectos=proys,
    )
    base = CV_DIR / str(item_id)
    (base.with_suffix(".txt")).write_text(cvlib.to_text(generated), encoding="utf-8")
    (base.with_suffix(".md")).write_text(cvlib.to_markdown(generated), encoding="utf-8")
    (base.with_suffix(".html")).write_text(cvlib.to_html(generated), encoding="utf-8")
    try:
        cvlib.to_docx(generated, base.with_suffix(".docx"))
    except Exception:
        pass

    rel = str(base.relative_to(BASE_DIR)).replace("\\", "/")
    db.update("oferta", item_id, {
        "compatibilidad": analisis.get("score", 0),
        "analisis": analisis,
        "cv_path": rel,
        "cv_idioma": lang,
    })
    num = len([v for v in db.get_all("cv_version", "id DESC") if v["oferta_id"] == item_id]) + 1
    db.insert("cv_version", {
        "oferta_id": item_id,
        "idioma": lang,
        "metodo": "IA" if con_ia else "reglas",
        "compatibilidad": analisis.get("score", 0),
        "marca": f"v{num}" + (" · con marcadores" if marcadores else ""),
        "datos": json.dumps(generated, ensure_ascii=False),
    })
    return RedirectResponse(f"/postulaciones/{item_id}?ok=An%C3%A1lisis+y+CV+generados", status_code=303)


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

def _entrevista_redir(
    oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0,
    ok: str = "", error: str = "",
) -> RedirectResponse:
    params: dict[str, Any] = {}
    if oferta_id:
        params["oferta_id"] = oferta_id
    if experiencia_id:
        params["experiencia_id"] = experiencia_id
    if proyecto_id:
        params["proyecto_id"] = proyecto_id
    if ok:
        params["ok"] = ok
    if error:
        params["error"] = error
    dest = "/entrevista" + (f"?{urlencode(params)}" if params else "")
    return RedirectResponse(dest, status_code=303)


def _preguntas_filtradas(oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0) -> list[dict[str, Any]]:
    preguntas = db.get_all("entrevista", "id DESC")
    if experiencia_id:
        return [p for p in preguntas if p.get("experiencia_id") == experiencia_id]
    if proyecto_id:
        return [p for p in preguntas if p.get("proyecto_id") == proyecto_id]
    if oferta_id:
        return [p for p in preguntas if p.get("oferta_id") == oferta_id]
    return preguntas


@app.get("/entrevista", response_class=HTMLResponse)
def entrevista(
    request: Request, oferta_id: int = 0, experiencia_id: int = 0, proyecto_id: int = 0,
    ok: str = "", error: str = "",
):
    oferta = db.get_one("oferta", oferta_id) if oferta_id else None
    experiencia = db.get_one("experiencia", experiencia_id) if experiencia_id else None
    proyecto = db.get_one("proyecto", proyecto_id) if proyecto_id else None
    preguntas = _preguntas_filtradas(oferta_id, experiencia_id, proyecto_id)
    marcadores = db.get_all("marcador", "id DESC")
    experiencias = db.get_all("experiencia")
    proyectos = db.get_all("proyecto")
    foco_nombre = ""
    if experiencia:
        foco_nombre = experiencia.get("cargo", "") + (f" · {experiencia.get('empresa')}" if experiencia.get("empresa") else "")
    elif proyecto:
        foco_nombre = proyecto.get("nombre", "") or "Proyecto personal"
    elif oferta:
        foco_nombre = oferta.get("titulo", "")
    return templates.TemplateResponse(request, "entrevista.html", ctx(
        request, active="entrevista", oferta=oferta, ofertas=db.get_all("oferta", "fecha_captura DESC, id DESC"),
        experiencia=experiencia, proyecto=proyecto, foco_nombre=foco_nombre,
        experiencias=experiencias, proyectos=proyectos,
        exps_map={e["id"]: (e.get("cargo") or f"Experiencia {e['id']}") for e in experiencias},
        proys_map={p["id"]: (p.get("nombre") or f"Proyecto {p['id']}") for p in proyectos},
        preguntas=preguntas, marcadores=marcadores, ok=ok, error=error))


@app.post("/entrevista/generar")
async def entrevista_generar(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    oferta = db.get_one("oferta", oferta_id) if oferta_id else None
    experiencia = db.get_one("experiencia", experiencia_id) if experiencia_id else None
    proyecto = db.get_one("proyecto", proyecto_id) if proyecto_id else None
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
        }
    elif proyecto:
        foco = {
            "tipo": "proyecto", "id": proyecto_id,
            "nombre": proyecto.get("nombre") or "ese proyecto",
            "descripcion": proyecto.get("descripcion", ""),
        }
    # Reemplaza solo preguntas anteriores del mismo foco que sigan sin respuesta.
    for p in db.get_all("entrevista"):
        if experiencia_id:
            mismo_foco = p.get("experiencia_id") == experiencia_id
        elif proyecto_id:
            mismo_foco = p.get("proyecto_id") == proyecto_id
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
    return _entrevista_redir(oferta_id, experiencia_id, proyecto_id, ok="Preguntas generadas")


@app.post("/entrevista/guardar")
async def entrevista_guardar(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    for key, value in form.multi_items():
        if key.startswith("respuesta_"):
            pid = key.replace("respuesta_", "")
            if pid.isdigit():
                db.update("entrevista", int(pid), {"respuesta": str(value)})
    return _entrevista_redir(oferta_id, experiencia_id, proyecto_id, ok="Respuestas guardadas")


@app.post("/entrevista/extraer")
async def entrevista_extraer(request: Request):
    form = await request.form()
    oferta_id = int(str(form.get("oferta_id", "0")) or 0)
    experiencia_id = int(str(form.get("experiencia_id", "0")) or 0)
    proyecto_id = int(str(form.get("proyecto_id", "0")) or 0)
    # Guarda lo escrito aunque el usuario pulse «Extraer» sin pulsar antes «Guardar».
    for key, value in form.multi_items():
        if key.startswith("respuesta_"):
            pid = key.replace("respuesta_", "")
            if pid.isdigit():
                db.update("entrevista", int(pid), {"respuesta": str(value)})
    preguntas = _preguntas_filtradas(oferta_id, experiencia_id, proyecto_id)
    respondidas = [p for p in preguntas if str(p.get("respuesta", "")).strip()]
    if not respondidas:
        return _entrevista_redir(
            oferta_id, experiencia_id, proyecto_id,
            error="Responde al menos una pregunta para extraer marcadores")
    answers = [{"id": p["id"], "pregunta": p["pregunta"], "respuesta": p["respuesta"]} for p in respondidas]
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
        db.insert("marcador", {
            "entrevista_id": respondidas[0]["id"], "oferta_id": oferta_id or None,
            "texto": texto, "tipo": m.get("tipo", "logro"),
            "cargo_id": m.get("cargo_id") or experiencia_id or None,
            "proyecto_id": m.get("proyecto_id") or proyecto_id or None,
            "evidencia": evidencia, "aceptado": 1,
        })
        existentes.add(texto.casefold())
        guardados += 1
    return _entrevista_redir(
        oferta_id, experiencia_id, proyecto_id,
        ok=f"{guardados} marcadores extraídos")


@app.post("/marcador/{item_id}/aceptar")
def marcador_aceptar(item_id: int):
    m = db.get_one("marcador", item_id)
    if m:
        db.update("marcador", item_id, {"aceptado": 0 if m.get("aceptado") else 1})
    return RedirectResponse("/entrevista?ok=Marcador+actualizado", status_code=303)


@app.post("/marcador/{item_id}/eliminar")
def marcador_eliminar(item_id: int):
    db.delete("marcador", item_id)
    return RedirectResponse("/entrevista?ok=Marcador+eliminado", status_code=303)


# ----------------------------------------------------------------- config ----

@app.get("/config", response_class=HTMLResponse)
def config(request: Request, ok: str = "", error: str = ""):
    cfg = ai.load_config()
    return templates.TemplateResponse(request, "config.html", ctx(
        request, active="config", config=cfg, custom=cfg.get("custom", []),
        ok=ok, error=error))


@app.post("/config/guardar")
async def config_guardar(request: Request):
    form = await request.form()
    actual = ai.load_config()
    cfg: dict[str, Any] = {
        "provider": str(form.get("provider", "none")),
        "openai": {
            "api_key": str(form.get("openai_key", "")),
            "model": str(form.get("openai_model", "gpt-4o-mini")),
            "base_url": str(form.get("openai_base", "https://api.openai.com/v1")),
        },
        "anthropic": {
            "api_key": str(form.get("anthropic_key", "")),
            "model": str(form.get("anthropic_model", "claude-3-5-haiku-latest")),
            "base_url": str(form.get("anthropic_base", "https://api.anthropic.com/v1")),
        },
        "ollama": {
            "model": str(form.get("ollama_model", "llama3.1")),
            "base_url": str(form.get("ollama_base", "http://localhost:11434")),
        },
        "custom": actual.get("custom", []),
    }
    ai.save_config(cfg)
    return RedirectResponse("/config?ok=Configuraci%C3%B3n+guardada", status_code=303)


@app.post("/api/probar-ia")
async def api_probar_ia():
    return JSONResponse(ai.test_provider())


@app.post("/api/modelos")
async def api_modelos(request: Request):
    body = await request.json()
    return JSONResponse(ai.list_models(
        str(body.get("id", "")), str(body.get("base_url", "")), str(body.get("api_key", ""))
    ))


# ------------------------------------------------------------- conectar ----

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


@app.post("/conectar/{item_id}/desconectar")
def conectar_desconectar(item_id: str):
    ai.disconnect_engine(item_id)
    return RedirectResponse("/conectar?ok=Motor+desconectado", status_code=303)
