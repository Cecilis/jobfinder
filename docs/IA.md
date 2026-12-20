# Proveedores de IA

La app tiene una capa desacoplada (`app/ai.py`). Puedes cambiar de proveedor sin tocar el resto del código, desde **Configuración** (`/config`) o editando `config.json`.

## Modos disponibles

| `provider` | Requisitos | Comentario |
|---|---|---|
| `none` | Ninguno | **Por defecto.** Parser por reglas, análisis por palabras clave, sin reescritura. |
| `openai` | API key | Modelo por defecto `gpt-4o-mini`. |
| `anthropic` | API key | Modelo por defecto `claude-3-5-haiku-latest`. |
| `ollama` | Ollama en local | Gratis y privado. Modelo por defecto `llama3.1`. |
| `<id personalizado>` | Motor agregado en Configuración | Cualquier API compatible; ver sección siguiente. |

`config.example.json` es la plantilla. `config.json` se crea al guardar desde la interfaz y está excluido de Git para no subir claves.

## Agregar otros motores de IA

En **Configuración → Agregar otro motor de IA** puedes registrar servicios adicionales sin tocar el código. Se guardan en el array `custom` de `config.json`:

```json
{
  "provider": "groq",
  "custom": [
    {
      "id": "groq",
      "name": "Groq",
      "style": "openai",
      "base_url": "https://api.groq.com/openai/v1",
      "api_key": "gsk_...",
      "model": "llama-3.3-70b-versatile"
    }
  ]
}
```

Campos:

| Campo | Descripción |
|---|---|
| `id` | Identificador único (se genera automáticamente desde el nombre). No puede repetir los integrados. |
| `name` | Nombre visible en la lista y en el selector. |
| `style` | `openai` (chat/completions), `anthropic` (messages) u `ollama` (api/chat). |
| `base_url` | URL base del servicio, sin barra final. |
| `model` | Nombre exacto del modelo que espera ese servicio. |
| `api_key` | Opcional para motores locales; necesario para la mayoría de servicios remotos. |

Ejemplos de URL base según el estilo:

- **OpenAI-compatible**: Groq `https://api.groq.com/openai/v1`, OpenRouter `https://openrouter.ai/api/v1`, DeepSeek `https://api.deepseek.com`, Together `https://api.together.xyz/v1`, Mistral `https://api.mistral.ai/v1`, LM Studio `http://localhost:1234/v1`, vLLM `http://localhost:8000/v1`.
- **Anthropic-compatible**: `https://api.anthropic.com/v1` o un proxy que implemente `/messages`.
- **Ollama-compatible**: `http://localhost:11434` o un servidor remoto que exponga `/api/chat`.

Después de agregarlo usa **«Usar este»**, o selecciónalo en el desplegable y guarda. El botón **«Probar conexión»** comprueba que el motor responde en JSON antes de usarlo en serio. Para quitarlo, pulsa **«Eliminar»**; si era el activo, la app vuelve a `none`.

Nota: los motores personalizados con estilo OpenAI no envían `response_format`, porque no todos lo soportan; la instrucción de devolver JSON va en el prompt.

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
- Con cualquier motor remoto (integrado o personalizado), el texto de la oferta y tu perfil se envían a ese servicio al pulsar *Extraer*, *Analizar* o *Afinar*.
- Con `ollama` o un motor local (LM Studio, vLLM), nada sale de tu máquina.

## Límites de la extracción por URL

La descarga usa `requests` + BeautifulSoup sobre HTML visible. No ejecuta JavaScript ni bypassa logins. Si el anuncio no se puede leer, la app lo indica y puedes pegar el texto manualmente.
