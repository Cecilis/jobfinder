# Proveedores de IA

La app tiene una capa desacoplada (`app/ai.py`). Puedes cambiar de proveedor sin tocar el resto del código desde **Modelos IA** (`/conectar`) o editando `config.json`.

## Modos disponibles

| `provider` | Requisitos | Comentario |
|---|---|---|
| `none` | Ninguno | **Por defecto.** Parser por reglas, análisis por palabras clave, sin reescritura. |
| `openai` | API key | Modelo por defecto `gpt-4o-mini`. |
| `anthropic` | API key | Modelo por defecto `claude-3-5-haiku-latest`. |
| `ollama` | Ollama en local | Gratis y privado. Modelo por defecto `llama3.1`. |
| `<id personalizado>` | Motor agregado en Modelos IA | Cualquier API compatible; ver sección siguiente. |

`config.example.json` es la plantilla. `config.json` se crea al guardar desde la interfaz y está excluido de Git para no subir claves.

## Agregar otros motores de IA

Todo se gestiona en un solo sitio: **Modelos IA** (`/conectar`). La antigua pantalla **Ajustes** se eliminó porque duplicaba la configuración de los motores integrados; `/config` redirige a Modelos IA. El modo reglas se activa desde el botón **Usar modo reglas (sin IA)** sin borrar las claves guardadas.

Al conectar un motor personalizado se guarda en el array `custom` de `config.json`:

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

En **Modelos IA**, elige el motor en el desplegable, pega la key y pulsa **«Conectar y activar»**. El botón **«Probar conexión»** verifica que responde en JSON. En la lista de motores conectados puedes **Activar** otro sin volver a escribir la key o **Desconectar**; si desconectas el activo, la app vuelve a `none`. El botón **«Usar modo reglas (sin IA)»** cambia a `none` sin borrar la configuración.

Nota: los motores personalizados con estilo OpenAI no envían `response_format`, porque no todos lo soportan; la instrucción de devolver JSON va en el prompt.

## Ejemplo: Gemini en `config.json`

`config.json` está en la raíz del proyecto (`D:\Aplicaciones\JobFinder_Workspace\config.json`). Ya viene con una entrada de Gemini lista; solo falta poner la key y activarla. Así debe quedar el archivo:

```json
{
  "provider": "gemini",
  "openai": {
    "api_key": "",
    "model": "gpt-4o-mini",
    "base_url": "https://api.openai.com/v1"
  },
  "anthropic": {
    "api_key": "",
    "model": "claude-3-5-haiku-latest",
    "base_url": "https://api.anthropic.com/v1"
  },
  "ollama": {
    "model": "llama3.1",
    "base_url": "http://localhost:11434"
  },
  "custom": [
    {
      "id": "gemini",
      "name": "Gemini",
      "style": "openai",
      "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
      "api_key": "AIzaTU_API_KEY_AQUI",
      "model": "gemini-2.5-flash"
    }
  ]
}
```

Qué cambiar respecto a la configuración inicial:

1. `"provider": "none"` → `"provider": "gemini"`. Ese valor debe coincidir con el `id` del motor. Si prefieres seguir en modo reglas, déjalo en `none`.
2. `"api_key": ""` → pega tu key de <https://aistudio.google.com/apikey> (empieza por `AIza`).
3. `"model"` → el ID exacto del modelo disponible para tu key. El ejemplo usa `gemini-2.5-flash`. Para listar los tuyos:

   ```bash
   curl https://generativelanguage.googleapis.com/v1beta/openai/models \
     -H "Authorization: Bearer AIzaTU_API_KEY_AQUI"
   ```

4. No añadas `/chat/completions` a `base_url`: la app lo agrega sola. Tampoco barra final.

Tras guardar el archivo, recarga la página. La etiqueta de la barra superior debe mostrar `Gemini (gemini-2.5-flash)` y el botón **Probar conexión** debe responder «Conexión correcta». Si sale `400 INVALID_ARGUMENT` o `503`, el modelo no está disponible para tu key; cópialo de la lista del punto 3.

## Importar CV con IA

Con un motor activo, **Importar CV** envía el texto extraído del archivo al modelo para separar perfil, experiencia (cargo, empresa, fechas, modalidad y logros), educación, idiomas, certificaciones y habilidades. La vista previa indica «Extraído con <motor>». Si el motor falla, se usa automáticamente el parser local, que entiende fechas mes/año (`Junio 2026 – Presente`) y encabezados `Cargo | Empresa — Remoto, País`. En ambos casos se aplica la regla de no inventar y puedes editar todo antes de aplicar.

Para hacerlo desde la interfaz en vez de a mano, los valores del formulario son los mismos: nombre `Gemini`, estilo **OpenAI-compatible**, base URL `https://generativelanguage.googleapis.com/v1beta/openai`, modelo y API key. Luego **Usar este** y **Probar conexión**.

> `config.json` está excluido de Git. El repo solo contiene `config.example.json` como plantilla vacía, para no subir tu key.

## Modelos IA: conectar, activar y desconectar

En **Modelos IA** (`/conectar`) hay **un solo formulario** para todos los motores:

1. Elige el motor en el desplegable (OpenAI, Anthropic, Gemini, Ollama o cualquiera que hayas agregado). Los campos comunes —nombre, estilo de API, base URL y modelo— se rellenan automáticamente con los valores de ese motor.
2. Pulsa **«Abrir página de clave ↗»**: se abre el sitio oficial donde se genera la API key. Si la key ya estaba guardada, déjala vacía para conservarla.
3. Pulsa **«Cargar modelos»** para consultar, con esa misma key, los modelos disponibles en tu cuenta. Se muestran en la ayuda del campo **Modelo**, para que elijas uno que realmente tengas. También se cargan solos al cambiar de motor si ya hay una key guardada.
4. Pulsa **«Conectar y activar»** y después **«Probar conexión»** para verificar que responde en JSON.

La consulta usa el endpoint de modelos de cada proveedor: `/models` para OpenAI-compatible y Anthropic (con `Authorization: Bearer` o `x-api-key` según corresponda) y `/api/tags` para Ollama. No necesitas registrar ninguna app: basta la API key. Si el proveedor no permite listar modelos, el campo sigue aceptando el ID escrito a mano.

Debajo, la sección **«Motores conectados»** es solo una lista: cada motor tiene su botón **«Activar»** (si no es el activo) y **«Desconectar»**. Para los integrados desconectar limpia la key y restaura los valores por defecto; para los personalizados elimina la entrada. Si el motor desconectado era el activo, la app vuelve a `none`. No hay otros lugares para dar de alta o quitar motores: todo está en **Modelos IA**.

Este flujo **no es OAuth**: un `connect` como el de OpenCode requiere registrar una aplicación OAuth (client ID/secret) en cada proveedor. Lo que se implementa aquí es el flujo de API key, que es lo que estas APIs permiten sin registro previo. Los motores que añadas tú aparecen también en la lista y se pueden desconectar desde la misma página.

## Qué hace cada función con IA

- **Extraer datos de una oferta**: convierte texto/URL en los campos estructurados de `oferta`.
- **Importar un CV**: separa perfil, cargos, fechas, logros, educación e idiomas desde un archivo.
- **Analizar compatibilidad**: genera score, coincidencias, faltantes y consejos.
- **Adaptar el CV**: propone el orden de logros y habilidades más relevante para la oferta.
- **Afinar un logro**: reescribe una línea para expresarla mejor.
- **Detectar idioma**: decide el idioma del CV generado.
- **Listar modelos**: consulta los modelos disponibles con tu credencial.

En todas las funciones, si no hay motor activo o la llamada falla, se usa el método heurístico correspondiente. Las propuestas de la IA que afectan al CV se validan carácter por carácter contra tus datos: si aparece cualquier texto que no esté literalmente en tu perfil, se descarta la propuesta y se usa el orden determinista.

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
