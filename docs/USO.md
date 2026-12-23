# Guía de uso

Flujo recomendado, de principio a fin.

## 1. Preparar tu información base

Entra en **Mi data** (`/perfil`) y completa, en este orden:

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

## 3. Analizar y generar el CV

Abre la oferta guardada y pulsa **Analizar y generar CV**. La app:

1. Compara tu perfil con los requisitos y calcula un porcentaje de compatibilidad.
2. Muestra coincidencias, requisitos que no aparecen en tu perfil y consejos.
3. Genera un CV en el idioma de la oferta (o el que elijas en el formulario).

Los archivos quedan en `data/cv/<id>.txt`, `.md`, `.docx` y `.html`. Desde la página de la oferta puedes descargarlos o ver el contenido. Para enviar, usa preferiblemente **`.docx`** o el **`.html` impreso a PDF**.

Cada análisis guarda además una **versión** del CV en la base de datos, asociada a esa oferta. En **Versiones del CV** puedes ver el historial (`v1`, `v2`…), descargar cualquier versión en `.docx`/`.txt`/`.html` o **restaurarla** sin volver a llamar a la IA y sin gastar key.

## 4. Descubrir marcadores

En **Marcadores** (o desde la oferta, *Descubrir marcadores*):

1. Elige la oferta (opcional) y pulsa **Generar preguntas**. La app pregunta por proyectos, herramientas, resultados medibles y experiencia que el CV no muestra. Si entras desde **«Indagar»** en un cargo o proyecto, las preguntas se centran en ese elemento y los marcadores quedan vinculados a él.
2. Responde en texto libre: largo o corto, sin formato. Guarda las respuestas o pulsa directamente **Extraer marcadores** (también guarda lo escrito).
3. Pulsa **Extraer marcadores**. La IA propone datos concretos, pero **solo se guardan los que aparecen literalmente en tus respuestas**. Sin IA activa se usa un respaldo local que copia literalmente habilidades y frases de acción/cifras.
4. Acepta o descarta cada marcador. Los aceptados se incorporan al CV y al análisis de compatibilidad de esa oferta; si están ligados a un proyecto personal, se añaden a su bloque en la sección `PROYECTOS`.

Esto permite mejorar el CV sin inventar: no se añade nada que no hayas escrito tú, pero se expresa desde la perspectiva de lo que el reclutador y el ATS necesitan ver.

## 5. Ir afinando

Vuelve a **Mi data** cuando quieras: cualquier cambio que hagas se reflejará en los nuevos CVs que generes. Las ofertas ya analizadas conservan su CV anterior hasta que pulses *Analizar* de nuevo.
