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

4. **Habilidades, idiomas, educación y certificaciones**. El orden importa: el generador prioriza lo que coincide con la oferta.

> ¿Ya tienes un CV? Usa **Importar CV**. Sube un `.txt`, `.docx` o `.pdf`, revisa la vista previa y pulsa *Aplicar a mi perfil*. Luego afínalo a mano. Si reinicias la app antes de aplicar, la vista previa sigue disponible en *Vistas previas guardadas* (se conserva 30 días).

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

## 4. Ir afinando

Vuelve a **Mi data** cuando quieras: cualquier cambio que hagas se reflejará en los nuevos CVs que generes. Las ofertas ya analizadas conservan su CV anterior hasta que pulses *Analizar* de nuevo.
