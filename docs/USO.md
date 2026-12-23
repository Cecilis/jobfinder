# Guía de uso

Flujo recomendado, de principio a fin.

## 1. Preparar tu información base

Entra en **Data** (`/perfil`) y completa, en este orden:

1. **Datos personales**: nombre, título profesional, email, teléfono, ubicación, LinkedIn, GitHub y web.
2. **Resumen profesional**: 3–5 líneas con años de experiencia, stack y tipo de proyectos. Es el texto que aparecerá arriba del CV; mientras más concreto, mejor.
3. **Experiencia laboral**: una entrada por cargo. En **Logros y responsabilidades** escribe una idea por línea. Ejemplo:

   ```
   Diseñé y mantuve APIs REST con Python y FastAPI para 200.000 usuarios activos
   Migré la base de datos a PostgreSQL y reduje un 30% el tiempo de respuesta
   Coordiné entregas con el equipo usando Scrum y Jira
   ```

   Cuanto más concreto sea el logro (qué hiciste, con qué tecnología, qué resultado), más fácil será destacarlo después.

   Al **agregar una experiencia nueva**, la app abre automáticamente una indagación con preguntas concretas para ese cargo (qué hiciste, con qué herramientas, qué resultados medibles y qué decisiones tomaste). Puedes volver a esa indagación cuando quieras con el botón **«Indagar»** de cada cargo.

4. **Proyectos personales** (pestaña **Proyectos**): no se mezclan con la experiencia laboral, pero tienen su propia sección `PROYECTOS` en el CV. Cada proyecto admite nombre, descripción, URL, fechas, logros, tecnologías y la casilla **«Destacar siempre en el CV»**. Si no está destacado, solo aparece cuando es relevante para la oferta; si lo está, aparece siempre. Al crear un proyecto también se abre su indagación automática.

5. **Habilidades, idiomas, educación y certificaciones**. El orden importa: el generador prioriza lo que coincide con la oferta.

> ¿Ya tienes un CV? Usa **Importar CV**. Sube un `.txt`, `.docx` o `.pdf`, revisa la vista previa y elige cómo aplicarlo:
>
> - **Complementar**: conserva tu data actual, agrega los registros nuevos y completa campos vacíos o logros/habilidades que falten en registros repetidos. También añade los proyectos personales que detecte el CV.
> - **Reemplazar**: sustituye solo las secciones que el CV importado trae con datos (perfil, experiencia, proyectos, educación…). Las secciones que el CV no trae se conservan, junto con tus ofertas y versiones de CV. Si se reemplazan experiencias o proyectos, también se borran las preguntas y marcadores ligados a los anteriores. Pide confirmación antes de aplicar.
>
> Luego afínalo a mano. Si reinicias la app antes de aplicar, la vista previa sigue disponible en *Vistas previas guardadas* (se conserva 30 días) y desde ahí también puedes elegir entre complementar o reemplazar.

### Afinar un logro

En cada experiencia hay un botón **«Afinar línea actual»**. Coloca el cursor en la línea que quieres mejorar y pulsa el botón: se reescribe esa línea manteniendo cifras y palabras clave. Si no hay IA configurada, el texto queda igual y se indica el motivo.

## 2. Registrar una oferta

En **Postulaciones** → **Nueva oferta**:

- Pega la URL o el texto completo del anuncio en el paso 1 y pulsa **Extraer datos**.
- Revisa los campos del paso 2 y corrige lo que el extractor haya interpretado mal.
- Completa tus datos propios: **salario pedido**, **estado** y **notas**.
- Guarda.

Si la oferta está detrás de un login o usa mucho JavaScript, pega directamente el texto en la caja.

Los combos de ofertas (en **Ofertas** y en **Entrevistas**) muestran `empresa - fecha - cargo` para ubicarlas rápido cuando hay varias del mismo lugar. Si la oferta no tiene fecha de publicación, se usa la fecha de captura.

## 3. CV de prueba (preview) y CV final

Abre la oferta guardada y pulsa **Generar CV de prueba** para ver y guardar, asociada a esa oferta, la recomendación de cómo mostrar tu información: resumen sugerido, palabras clave, habilidades priorizadas, experiencias y logros destacados, proyectos incluidos y consejos. Puedes descargar ese preview en `.txt`, `.docx` o `.html`. No reemplaza tu CV final.

Pulsa **Analizar y generar CV** cuando quieras el CV final. La app:

1. Compara tu perfil con los requisitos y calcula un porcentaje de compatibilidad.
2. Muestra coincidencias, requisitos que no aparecen en tu perfil y consejos.
3. Guarda también un preview actualizado.
4. Genera un CV en el idioma de la oferta (o el que elijas en el formulario).

Los archivos quedan en `data/cv/<id>.txt`, `.md`, `.docx` y `.html`. Desde la página de la oferta puedes descargarlos o ver el contenido. Para enviar, usa preferiblemente **`.docx`** o el **`.html` impreso a PDF**.

Cada análisis guarda además una **versión** del CV en la base de datos, asociada a esa oferta. En **Versiones del CV** puedes ver el historial (`v1`, `v2`…), descargar cualquier versión en `.docx`/`.txt`/`.html` o **restaurarla** sin volver a llamar a la IA y sin gastar key.

## 4. Indagar experiencia, compartir algo más y preparar entrevistas

En **Entrevistas**:

1. **Por experiencia o proyecto**: elige un cargo o proyecto y pulsa **Indagar**. Las preguntas indagan funciones concretas, herramientas, tecnologías, procedimientos, alcance y resultados. Al crear una experiencia o proyecto nuevo, la indagación se abre automáticamente.
2. **General · algo más que quieras compartir**: escribe libremente cursos, voluntariado, herramientas, logros u otra información extra y pulsa **Guardar y extraer marcadores**.
3. **Soporte para entrevistas por oferta**: elige la oferta (combo `empresa - fecha - cargo`) y genera preguntas para preparar la entrevista. Los marcadores de la oferta quedan como puntos a mencionar.
4. Responde en texto libre: largo o corto, sin formato. **Las respuestas se guardan por pregunta** y las ya respondidas no se borran al regenerar preguntas. Si una pregunta nueva se parece a otra que ya respondiste, se muestra tu respuesta anterior como referencia con el botón **Usar esta respuesta**.
5. Pulsa **Extraer marcadores**. La IA propone datos concretos, pero **solo se guardan los que aparecen literalmente en tus respuestas**. Sin IA activa se usa un respaldo local que copia literalmente habilidades y frases de acción/cifras.
6. Acepta o descarta cada marcador. Con **Añadir a logros** o **Añadir a habilidades** lo incorporas a la experiencia o proyecto para que quede guardado y lo puedas ajustar en **Data**. Los marcadores generales de habilidad se añaden a tus habilidades; los generales de logro se incluyen en «Competencias adicionales» del CV.

Esto permite mejorar el CV sin inventar: no se añade nada que no hayas escrito tú, pero se expresa desde la perspectiva de lo que el reclutador y el ATS necesitan ver.

## 5. Ir afinando

Vuelve a **Data** cuando quieras: cualquier cambio que hagas se reflejará en los nuevos CVs que generes. Las ofertas ya analizadas conservan su CV anterior hasta que pulses *Analizar* de nuevo.

## 6. Panel de Inicio

**Inicio** resume tu avance sin salir de la app: experiencias laborales, experiencia acumulada calculada con las fechas de tus cargos, ofertas registradas y aplicadas, CVs generados, CVs de prueba guardados, compatibilidad media, habilidades del perfil y habilidades con más experiencia (según los cargos y proyectos donde las has asignado), postulaciones por estado, preguntas respondidas, marcadores activos y últimos CV generados. El menú superior queda en **Inicio · Importar CV · Data · Ofertas · Modelos IA**; la indagación y las entrevistas se abren desde Data, desde cada oferta o desde las tarjetas de Inicio.
