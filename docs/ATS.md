# Plantilla compatible con ATS

## Qué es un ATS y por qué importa

Un *Applicant Tracking System* parsea el CV antes de que lo lea una persona. Los formatos que mejor se parsean son `.docx` y `.txt` con una estructura simple. Por eso la plantilla de `app/cv.py` evita deliberadamente:

- tablas, columnas y cuadros de texto;
- gráficos, iconos, fotos y barras de habilidades;
- encabezados y pies de página (muchos ATS los ignoran);
- fuentes y símbolos exóticos.

Y usa en su lugar:

- una sola columna;
- encabezados estándar traducidos (`WORK EXPERIENCE`, `EXPERIENCIA LABORAL`, …);
- viñetas simples (`-`);
- fechas en texto (`2021 – 2024`, `Actual`/`Present`);
- fuentes comunes (Calibri/Arial, 10.5–11 pt).

## Cómo se personaliza sin inventar

`build_cv()` recibe el perfil y la oferta. Extrae tokens de `titulo`, `detalle`, `requisitos` e `idiomas` de la oferta y, con esa lista:

1. Ordena las **experiencias** por número de tokens coincidentes.
2. Ordena los **logros** de cada experiencia de mayor a menor coincidencia.
3. Ordena las **habilidades** con el mismo criterio.
4. Usa el **resumen literal** del perfil.

No se añade texto nuevo: solo se reordena lo que ya está guardado. El resultado es un CV que «destaca» lo valioso para esa oferta sin cambiar hechos, cifras ni responsabilidades.

## Idioma del CV

El idioma se toma del campo *Idioma del CV a generar* de la oferta. Si se deja en blanco, se detecta automáticamente del texto del anuncio. Hay encabezados para español, inglés, portugués, francés y alemán.

## Formatos generados

| Formato | Uso recomendado |
|---|---|
| `.docx` | El más aceptado por ATS. Descárgalo y envíalo tal cual. |
| `.txt` | Respaldo sin estilos; útil para pegar en formularios. |
| `.html` | Ábrelo en el navegador e *Imprimir → Guardar como PDF*. |
| `.md` | Vista rápida en texto; no suele enviarse a un ATS. |

Los archivos se guardan en `data/cv/<id>.<formato>` y se descargan desde la página de la oferta.
