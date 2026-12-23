# Diccionario de datos

Tablas de SQLite (definidas en `app/db.py`) y significado de cada campo.

## `profile` (una sola fila, `id = 1`)

| Campo | Descripción |
|---|---|
| `nombre` | Nombre completo que encabeza el CV. |
| `titulo` | Título profesional (ej. «Desarrollador Backend»). |
| `email`, `telefono` | Datos de contacto. |
| `ubicacion` | Ciudad/país del candidato. |
| `linkedin`, `github`, `web` | Enlaces profesionales. |
| `resumen` | Resumen profesional; se usa literal en el CV. |
| `updated_at` | Última modificación. |

## `experiencia`

| Campo | Descripción |
|---|---|
| `cargo`, `empresa` | Puesto y organización. |
| `ubicacion`, `modalidad` | Lugar y modalidad (Remoto / Híbrido / En sitio). |
| `fecha_inicio`, `fecha_fin`, `actual` | Periodo; `actual` muestra «Actual/Present» en el CV. |
| `logros` | Array JSON de logros (uno por línea en el formulario). **Fuente principal del CV.** |
| `skills` | Array JSON de habilidades usadas en ese cargo. |
| `descripcion`, `orden` | Texto adicional y orden de aparición. |

## `proyecto` (proyectos personales)

No son experiencias laborales: se guardan aparte y se muestran en su propia sección `PROYECTOS` del CV.

| Campo | Descripción |
|---|---|
| `nombre`, `descripcion`, `url` | Nombre, explicación breve y enlace del proyecto. |
| `fecha_inicio`, `fecha_fin` | Periodo del proyecto (opcional). |
| `logros` | Array JSON de logros/resultados (uno por línea en el formulario). |
| `skills` | Array JSON de tecnologías o habilidades usadas. |
| `destacado` | `1` = aparece siempre en el CV; `0` = solo si es relevante para la oferta. |
| `orden` | Orden de aparición. |

## `educacion`, `idioma`, `certificacion`, `skill`

Catálogos auxiliares con `titulo/nombre`, institución/emisor, fechas, nivel y `orden`. El generador reordena estos bloques por relevancia pero no cambia su contenido.

## `oferta` (postulación)

| Campo | Descripción |
|---|---|
| `titulo` | Nombre del cargo ofertado. |
| `empresa` | Empresa que publica. |
| `url` | Enlace original de la oferta. |
| `fecha_publicacion` | Fecha y hora en que se publicó la oferta. |
| `fecha_captura` | Momento en que se guardó en la app. |
| `detalle` | Texto de lo que pide la oferta. |
| `requisitos` | Array JSON de requisitos extraídos. |
| `idiomas` | Array JSON de idiomas pedidos. |
| `salario_publicado` | Salario que indica el anuncio. |
| `salario_candidato` | Salario pedido por el candidato. |
| `modalidad` | `Remoto`, `Híbrido` o `En sitio`. |
| `lugar_pais` | País de la oferta. |
| `paises_admitidos` | Array JSON de países admitidos si es remoto. |
| `estado` | `Nueva`, `Aplicada`, `Entrevista`, `Rechazada`, `Oferta`. |
| `compatibilidad` | Score 0–100 calculado al analizar. |
| `analisis` | JSON con `score`, `coincidencias`, `faltantes`, `consejos`, `resumen_sugerido` y `metodo`. |
| `cv_path`, `cv_idioma` | Ruta base del CV generado e idioma usado. |
| `notas` | Notas personales sobre la postulación. |

## `cv_version`

Una fila por cada CV generado, **por oferta** (historial de versiones).

| Campo | Descripción |
|---|---|
| `oferta_id` | Oferta a la que pertenece esta versión. |
| `idioma`, `metodo`, `compatibilidad` | Idioma del CV, `IA`/`reglas` y score calculado. |
| `marca` | Etiqueta visible (`v1`, `v2 · con marcadores`…). |
| `datos` | JSON con la estructura generada; permite regenerar archivos sin IA. |
| `created_at` | Fecha de la versión. |

## `oferta_preview`

Cada **CV de prueba (preview)** guardado asociado a una oferta.

| Campo | Descripción |
|---|---|
| `oferta_id` | Oferta a la que pertenece el preview. |
| `idioma`, `metodo`, `compatibilidad` | Idioma, `IA`/`reglas` y score usado. |
| `datos` | JSON con el CV generado para el preview; permite descargarlo sin IA. |
| `recomendaciones` | JSON con resumen sugerido, palabras clave, habilidades/experiencias/logros priorizados, proyectos, consejos y faltantes. |
| `created_at` | Fecha de creación. |

## `entrevista` y `marcador`

| Tabla / campo | Descripción |
|---|---|
| `entrevista.oferta_id` | Oferta asociada a la pregunta (vacío y sin experiencia/proyecto = general). |
| `entrevista.experiencia_id` | Experiencia indagada (al crear una experiencia o pulsar «Indagar»). |
| `entrevista.proyecto_id` | Proyecto personal indagado (al crear un proyecto o pulsar «Indagar»). |
| `entrevista.pregunta` / `respuesta` | Pregunta generada y respuesta libre del candidato. |
| `marcador.texto` | Dato concreto extraído, copiado literalmente de una respuesta. |
| `marcador.tipo` | `logro` o `skill`. |
| `marcador.oferta_id` | Oferta a la que pertenece (opcional). |
| `marcador.cargo_id` | Experiencia a la que se asocia en el CV (opcional). |
| `marcador.proyecto_id` | Proyecto personal al que se asocia en el CV (opcional). |
| `marcador.evidencia` | Frase literal de la respuesta de la que sale. |
| `marcador.aceptado` | Si está activo y se usa en el CV. |

## `importacion`

Guarda el resultado de un CV subido mientras se muestra la vista previa. **Persiste entre reinicios**: las vistas previas aparecen en *Importar CV → Vistas previas guardadas* y pueden verse, aplicarse o descartarse. Se eliminan al aplicarlas, al descartarlas o automáticamente a los 30 días.

| Campo | Descripción |
|---|---|
| `id` | Identificador de la vista previa (está en la URL `/importar/<id>`). |
| `data` | JSON con el resultado estructurado del CV: `profile`, `experiencias`, `proyectos`, `educacion`, `idiomas`, `certificaciones`, `skills` y `metodo`. |
| `created_at` | Fecha de creación; se usa para la limpieza a los 30 días. |
