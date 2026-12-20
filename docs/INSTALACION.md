# Requisitos e instalación

## Qué se necesita

| Requisito | Detalle | Obligatorio |
|---|---|---|
| **Python 3.10 o superior** | Verificado con Python 3.15. `python --version` para comprobarlo. | Sí |
| **pip** | Viene con Python. `python -m pip --version`. | Sí |
| **Sistema operativo** | Windows, macOS o Linux. El atajo `iniciar.bat` es solo para Windows. | Sí |
| **Puerto 8000 libre** | La app escucha en `http://127.0.0.1:8000`. | Sí |
| **Conexión a internet** | Solo para instalar dependencias la primera vez y, si aplica, para consultar motores de IA en la nube. | Sí (instalación) |
| **Git** | Solo para clonar/actualizar el repositorio. | No |
| **API key** | Únicamente si usas OpenAI, Anthropic u otro motor remoto. | No |
| **Ollama** | Solo si prefieres un modelo local y gratuito. | No |

La app **no necesita** base de datos externa, servidor, cuenta de usuario ni docker: SQLite se crea solo.

## Dependencias (se instalan automáticamente)

De `requirements.txt`:

- `fastapi`, `uvicorn[standard]`: servidor y rutas web.
- `jinja2`: plantillas HTML.
- `python-multipart`: formularios y subida de archivos.
- `requests`, `beautifulsoup4`: lectura de URLs y llamadas a motores de IA.
- `python-docx`: lectura/escritura de `.docx`.
- `pdfplumber`: lectura de CVs en `.pdf`.

## Instalación en Windows (la más rápida)

1. Descarga o clona el repositorio.
2. Doble clic en **`iniciar.bat`**.
3. Espera a que termine `pip install` y a que aparezca `Uvicorn running on http://127.0.0.1:8000`.
4. Abre <http://127.0.0.1:8000> en el navegador.

## Instalación manual (cualquier sistema)

```bash
cd JobFinder_Workspace
python -m pip install -r requirements.txt
python run.py
```

Para clonar el repositorio privado:

```bash
git clone https://github.com/Cecilis/jobfinder.git
cd jobfinder
```

## Verificación rápida

- <http://127.0.0.1:8000> → panel de inicio.
- <http://127.0.0.1:8000/docs> → documentación automática de la API.
- En **Configuración** → **Probar conexión**: con `provider = none` indica que no hay motor activo (es correcto); con un motor configurado confirma que responde.

La primera ejecución crea:

```
data/jobfinder.db     base de datos SQLite (vacía)
data/cv/              CVs generados
data/uploads/         archivos de CV importados
config.json           configuración local (a partir de config.example.json)
```

`data/` y `config.json` están excluidos de Git: ningún dato personal ni API key se sube al repositorio.

## Configuración opcional de IA

Sin hacer nada, la app usa reglas y palabras clave. Para activar un modelo:

1. Entra en **Configuración**.
2. Elige entre OpenAI, Anthropic, Ollama o un **motor personalizado** (ver [IA.md](IA.md)).
3. Guarda y pulsa **Probar conexión**.

Si usas Ollama, antes debes tenerlo instalado y con un modelo descargado, por ejemplo:

```bash
ollama pull llama3.1
ollama serve
```

## Actualizar

```bash
git pull
python -m pip install -r requirements.txt
python run.py
```

Tu base de datos no se toca al actualizar.

## Problemas comunes

| Síntoma | Solución |
|---|---|
| `python no se reconoce` en Windows | Instala Python desde python.org y marca **Add Python to PATH**. |
| El puerto 8000 está ocupado | Cambia el puerto en `run.py` (`port=8001`) y abre esa URL. |
| Error al instalar `pdfplumber` / `python-docx` | Actualiza pip: `python -m pip install --upgrade pip`. |
| «Falta API key» al analizar | Configura la key en **Configuración** o vuelve a `none`. |
| Una URL no extrae datos | Pega el texto del anuncio; algunos sitios requieren login o JavaScript. |
| El `.pdf` no se importa | Prueba a exportar el CV a `.docx` o `.txt` desde tu editor. |
