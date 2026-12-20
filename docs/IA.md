# Proveedores de IA

La app tiene una capa desacoplada (`app/ai.py`). Puedes cambiar de proveedor sin tocar el resto del código, desde **Configuración** (`/config`) o editando `config.json`.

## Modos disponibles

| `provider` | Requisitos | Comentario |
|---|---|---|
| `none` | Ninguno | **Por defecto.** Parser por reglas, análisis por palabras clave, sin reescritura. |
| `openai` | API key | Modelo por defecto `gpt-4o-mini`. |
| `anthropic` | API key | Modelo por defecto `claude-3-5-haiku-latest`. |
| `ollama` | Ollama en local | Gratis y privado. Modelo por defecto `llama3.1`. |

`config.example.json` es la plantilla. `config.json` se crea al guardar desde la interfaz y está excluido de Git para no subir claves.

## Qué hace cada función con IA

- **Extraer datos de una oferta**: convierte texto/URL en los campos estructurados de `oferta`.
- **Analizar compatibilidad**: genera score, coincidencias, faltantes y consejos.
- **Afinar un logro**: reescribe una línea para expresarla mejor.
- **Detectar idioma**: decide el idioma del CV generado.

## Regla de «no inventar»

Todas las llamadas incluyen un system prompt con esta restricción:

> No inventes, no exageres y no añadas datos que no estén literalmente en la información del candidato. Solo puedes reordenar, destacar y redactar más claro lo que ya escribió.

Si el modelo falla, no hay respuesta válida o no hay proveedor configurado, la app cae automáticamente al método de respaldo correspondiente. Ninguna ruta depende de que haya una API key.

## Privacidad

- La base de datos y los CVs viven en `data/`, dentro de tu máquina.
- Con `provider = none` u `ollama`, ningún dato sale al exterior.
- Con OpenAI/Anthropic, el texto de la oferta y tu perfil se envían a ese proveedor al pulsar *Extraer*, *Analizar* o *Afinar*.

## Límites de la extracción por URL

La descarga usa `requests` + BeautifulSoup sobre HTML visible. No ejecuta JavaScript ni bypassa logins. Si el anuncio no se puede leer, la app lo indica y puedes pegar el texto manualmente.
