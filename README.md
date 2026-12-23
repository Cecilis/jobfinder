# JobFinder

Aplicación web local para centralizar tu experiencia laboral, registrar ofertas de empleo y generar CVs compatibles con ATS **sin inventar información**.

Tus datos se quedan en tu máquina: SQLite en `data/jobfinder.db`, sin cuentas ni servicios remotos.

## Características

- **Inicio**: dashboard con totales del perfil (experiencias, años acumulados, habilidades más usadas en cargos/proyectos, ofertas y aplicadas, CVs generados, compatibilidad media, entrevistas y marcadores) y últimas postulaciones.
- **Data**: perfil, experiencia con indagación automática al crear un cargo, proyectos personales en sección propia (destacados o relevantes para la oferta), logros afinables, educación, habilidades, idiomas y certificaciones.
- **Importar CV** desde `.txt`, `.docx` o `.pdf` con vista previa antes de aplicar; detecta también **proyectos personales** y permite elegir **complementar** la data existente o **reemplazar** las secciones que trae el CV nuevo. Usa el motor de IA si está activo y un parser local como respaldo. Las vistas previas persisten entre reinicios (30 días).
- **Acciones con estado de carga**: al enviar un formulario se bloquean los botones relacionados y se muestra un loader hasta que responde el servidor.
- **Postulaciones**: alta manual o automática pegando una URL o el texto de la oferta.
- **Campos de la oferta**: fecha/hora de publicación, detalle, cargo, requisitos, idiomas, salario publicado, salario pedido, modalidad, país, países admitidos, estado y notas.
- **Descubrir marcadores**: preguntas dirigidas a lo que el CV no muestra (también enfocadas a un cargo o proyecto); respuestas en texto libre y extracción literal de evidencias, sin inventar, con respaldo local sin IA.
- **Compatibilidad**: score 0–100, coincidencias, requisitos no encontrados y consejos.
- **Historial de CV por oferta**: cada análisis guarda una versión consultable, descargable y restaurable sin llamar a la IA.
- **CV ATS** adaptado a cada oferta e idioma, en `.docx`, `.txt`, `.html` y `.md`.
- **IA opcional**: funciona sin API key (reglas), admite OpenAI, Anthropic, Ollama y motores personalizados; **Modelos IA** es el único lugar para dar de alta, listar modelos disponibles con tu key, activar, probar, desconectar o pasar a modo reglas. Si está activa se usa en todas las etapas; si no, todo cae a reglas.

## Requisitos

- Python 3.10 o superior con `pip`.
- Puerto 8000 libre en la máquina.
- Internet solo para instalar dependencias la primera vez (y para motores de IA en la nube).
- Opcional: API key (OpenAI/Anthropic/otro) u Ollama para usar IA. Sin nada de esto, la app funciona con reglas.

Detalle completo y solución de problemas en [docs/INSTALACION.md](docs/INSTALACION.md).

## Inicio rápido

**Windows:** doble clic en `iniciar.bat`. Instala dependencias y abre <http://127.0.0.1:8000>.

**Manual / macOS / Linux:**

```bash
python -m pip install -r requirements.txt
python run.py
```

Requiere Python 3.10 o superior. La base de datos se crea automáticamente.

## Flujo de uso

1. Completa **Data**, especialmente el resumen y los logros de cada cargo. Revisa tu avance en **Inicio**.
2. En **Postulaciones → Nueva oferta**, pega el texto o la URL y extrae los datos.
3. Abre la oferta y pulsa **Analizar y generar CV**.
4. Descarga el `.docx` (o imprime el `.html` a PDF) y aplica.

## Documentación

| Documento | Contenido |
|---|---|
| [Requisitos e instalación](docs/INSTALACION.md) | Qué se necesita, instalación, verificación y problemas comunes. |
| [Guía de uso](docs/USO.md) | Flujo paso a paso y consejos para escribir los logros. |
| [Diccionario de datos](docs/CAMPOS.md) | Todas las tablas y campos de la base de datos. |
| [Plantilla ATS](docs/ATS.md) | Reglas ATS aplicadas y cómo se personaliza sin inventar. |
| [Proveedores de IA](docs/IA.md) | Configuración, asistente Conectar/Desconectar, regla de no invención y privacidad. |

## Estructura

```
app/
  main.py       rutas y lógica web
  db.py         esquema SQLite y acceso a datos
  ai.py         proveedores de IA + respaldo sin IA
  cv.py         plantilla ATS y generación de archivos
  parsers.py    importación de CVs y lectura de URLs
  templates/    páginas Jinja2
  static/       CSS y JS
docs/           documentación
data/           base de datos, CVs y subidas (excluido de Git)
config.json     configuración local con claves (excluido de Git)
```

## Configuración de IA

Sin configurar nada, la app usa reglas y coincidencia de palabras clave. Para mejorar la redacción, ve a **Modelos IA** y conecta `openai`, `anthropic`, `ollama` o un motor personalizado. Las instrucciones enviadas al modelo prohíben expresamente inventar datos; si falla, se usa el respaldo automático. Ver [docs/IA.md](docs/IA.md).

## Limitaciones

- Las ofertas tras login o cargadas con JavaScript pueden no extraerse; pega el texto manualmente.
- El importador de CV es heurístico: conviene revisar lo extraído.
- El análisis sin IA es una estimación por palabras clave.

## Licencia

[MIT](LICENSE) © 2026 Cecilis.
