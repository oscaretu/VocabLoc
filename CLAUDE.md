# VocabLoc - Asistente de Vocabulario Personal

## Descripcion del Proyecto
VocabLoc es una aplicacion de escritorio local en Python para aprender vocabulario en ingles "just-in-time".
El sistema monitoriza el portapapeles y responde a busquedas manuales. Cuando se activa con una palabra:
1. Comprueba si existe en una base de datos SQLite local.
2. Si existe: Muestra definicion guardada (EN + ES), frase de contexto y estadisticas de repaso.
3. Si no existe: Busca definicion en APIs externas (ingles y espanol), muestra sugerencia y permite guardar.
4. Ofrece enlaces profundos (Deep Links) a diccionarios externos (Linguee, Cambridge, Merriam-Webster).

## Arquitectura Tecnica
- **Lenguaje:** Python 3.10+
- **GUI:** `tkinter` con tema oscuro (dark theme).
- **Base de Datos:** SQLite nativo (`vocabloc.db`).
- **APIs externas (ingles):** Wiktionary REST API (primaria) + Free Dictionary API (fallback).
- **APIs externas (espanol):** Wiktionary ES Action API (primaria) + MyMemory Translation API (fallback).
- **HTTP:** `requests` con reintentos y timeout configurable.
- **Testing:** `pytest`.

## Estructura del Proyecto
```
VocabLoc/
  src/
    __init__.py
    config.py          # Constantes: rutas, URLs de APIs, configuracion de ventana.
    database.py        # Capa de persistencia SQLite (CRUD + migraciones).
    dictionary_api.py  # Consultas a APIs de diccionarios (EN + ES) con fallback.
    controller.py      # Logica de negocio: busqueda, guardado, eliminacion, actualizacion.
    gui.py             # Interfaz grafica con tkinter (dark theme, Markdown preview).
    app.py             # Pegamento entre GUI y Controller (callbacks).
    links.py           # Generador de URLs para diccionarios externos.
  tests/
    __init__.py
    test_database.py   # Tests de la capa de persistencia.
  main.py              # Punto de entrada (soporta --log para modo verbose).
  export.py            # Exportacion a JSON o CSV (compatible con Anki).
  requirements.txt     # Dependencias: requests, pytest.
  CLAUDE.md            # Este archivo.
```

## Comandos Principales
- **Instalar dependencias:** `pip install -r requirements.txt`
- **Ejecutar aplicacion:** `python main.py`
- **Ejecutar con logging:** `python main.py --log`
- **Ejecutar tests:** `pytest tests/ -v`
- **Exportar a JSON:** `python export.py`
- **Exportar a CSV:** `python export.py --format csv`

## Reglas de Codificacion
- Usar Type Hints en todas las funciones.
- Seguir PEP 8.
- Estructura modular: `database.py` (datos), `dictionary_api.py` (APIs), `controller.py` (logica), `gui.py` (interfaz), `app.py` (integracion).
- Manejo de errores: La aplicacion NO debe cerrarse si falla la conexion a internet o si el portapapeles esta vacio.
- Usar docstrings explicando los argumentos en todas las funciones.
- Comentarios explicativos pensados para personas poco expertas en Python.

## Schema de Base de Datos
Tabla `vocabulary`:
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `word` TEXT UNIQUE NOT NULL
- `definition` TEXT (definicion en ingles)
- `definition_es` TEXT (definicion en espanol)
- `context_sentence` TEXT (frase de contexto)
- `source_url` TEXT
- `date_added` TEXT NOT NULL (ISO 8601)
- `review_count` INTEGER DEFAULT 0

## Funcionalidades Implementadas

### Busqueda de palabras
- Busqueda manual escribiendo en el campo de texto o pulsando Enter.
- Buscador predictivo (autocomplete): al escribir 2+ caracteres, aparece un dropdown con palabras guardadas que coinciden con el prefijo. Seleccion con clic, Enter o teclas de flecha.
- Monitoreo automatico del portapapeles (con checkbox para pausarlo).
- Busqueda en BD local primero, luego APIs externas.

### Definiciones bilingues
- Definicion en ingles: Wiktionary EN -> Free Dictionary API (fallback).
- Definicion en espanol: Wiktionary ES -> MyMemory Translation (fallback).
- Botones de busqueda independientes para refrescar cada definicion.
- Autocompletado de definicion ES para palabras existentes sin ella.

### Gestion de vocabulario
- Guardar palabras nuevas con definicion, contexto y definicion ES.
- Actualizar palabras existentes (editar campos y pulsar Save).
- Eliminar palabras con dialogo de confirmacion.
- Contador de repasos (se incrementa cada vez que se busca una palabra guardada).

### Interfaz
- Tema oscuro con colores de alto contraste.
- Preview Markdown en la definicion (negrita, cursiva, encabezados, listas, codigo).
- Enlaces clicables a Linguee, Cambridge y Merriam-Webster.
- Feedback visual temporal ("Saved!", "Updated!", "Deleted!").
- Ventana siempre visible (topmost) con cierre via Escape.

### Exportacion
- Exportar toda la BD a JSON o CSV.
- Compatible con importacion en Anki u otras herramientas de flashcards.
