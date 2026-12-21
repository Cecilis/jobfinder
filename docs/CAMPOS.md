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

## `importacion`

Guarda el resultado de un CV subido mientras se muestra la vista previa. **Persiste entre reinicios**: las vistas previas aparecen en *Importar CV → Vistas previas guardadas* y pueden verse, aplicarse o descartarse. Se eliminan al aplicarlas, al descartarlas o automáticamente a los 30 días.

| Campo | Descripción |
|---|---|
| `id` | Identificador de la vista previa (está en la URL `/importar/<id>`). |
| `data` | JSON con el resultado estructurado del CV. |
| `created_at` | Fecha de creación; se usa para la limpieza a los 30 días. |
