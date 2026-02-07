# VocabLoc

Asistente de vocabulario personal para aprender ingles "just-in-time". Aplicacion de escritorio ligera que busca definiciones (en ingles y espanol), las guarda en una base de datos local y lleva un registro de repasos.

## Que hace

1. **Escribe o copia una palabra** y VocabLoc la busca automaticamente.
2. **Si ya la tenias guardada**: muestra tu definicion, contexto y cuantas veces la has repasado.
3. **Si es nueva**: busca la definicion en diccionarios online (ingles + espanol) y te deja guardarla.
4. **Enlaces directos** a Linguee, Cambridge y Merriam-Webster para profundizar.

## Captura de pantalla

```
+--------------------------------------------------+
| [ hello                          ] [Lookup] [ ] Pause |
|--------------------------------------------------|
| hello    /həˈloʊ/  (interjection)                |
|                                                    |
| Definition:                          [Preview]     |
| A greeting used when meeting someone.         [Q]  |
|                                                    |
| Definicion (ES):                                   |
| Saludo informal usado al encontrarse.         [Q]  |
|                                                    |
| Context:                                           |
| She said hello to everyone at the party.           |
|                                                    |
| Linguee   Cambridge   Merriam-Webster              |
|                                          Saved!    |
| [Save]  [Close]                         [Delete]   |
+--------------------------------------------------+
```

## Requisitos

- Python 3.10 o superior
- Conexion a internet (para buscar definiciones online; sin ella funciona con palabras ya guardadas)

## Instalacion

```bash
git clone <url-del-repositorio>
cd VocabLoc
pip install -r requirements.txt
```

## Uso

```bash
# Ejecutar la aplicacion
python main.py

# Ejecutar con logging detallado (muestra consultas SQL, llamadas a APIs, etc.)
python main.py --log
```

### Flujo basico

1. Escribe una palabra en el campo de texto y pulsa **Enter** o **Lookup**.
2. VocabLoc busca primero en tu base de datos local; si no la encuentra, consulta diccionarios online.
3. Edita la definicion o el contexto si quieres y pulsa **Save**.
4. La proxima vez que busques esa palabra, veras cuantas veces la has repasado.

### Clipboard automatico

VocabLoc monitoriza el portapapeles: si copias una palabra en cualquier programa, la busca automaticamente. Puedes desactivar esto marcando el checkbox **"Pause clipboard"**.

### Exportar datos

```bash
# Exportar a JSON (por defecto)
python export.py

# Exportar a CSV (compatible con Anki)
python export.py --format csv

# Exportar a un archivo especifico
python export.py --format csv -o mis_palabras.csv
```

## Tests

```bash
pytest tests/ -v
```

## Estructura del proyecto

```
VocabLoc/
  src/
    config.py          # Constantes y configuracion
    database.py        # Capa de persistencia SQLite
    dictionary_api.py  # Consultas a APIs de diccionarios
    controller.py      # Logica de negocio
    gui.py             # Interfaz grafica (tkinter)
    app.py             # Integracion GUI-Controller
    links.py           # Generador de enlaces externos
  tests/
    test_database.py   # Tests de base de datos
  main.py              # Punto de entrada
  export.py            # Exportacion JSON/CSV
```

## APIs utilizadas

| API | Uso | Tipo |
|-----|-----|------|
| [Wiktionary REST API](https://en.wiktionary.org/api/rest_v1/) | Definiciones en ingles (primaria) | Gratuita, sin key |
| [Free Dictionary API](https://dictionaryapi.dev/) | Definiciones en ingles (fallback) | Gratuita, sin key |
| [Wiktionary ES](https://es.wiktionary.org/) | Definiciones en espanol (primaria) | Gratuita, sin key |
| [MyMemory](https://mymemory.translated.net/) | Traduccion EN->ES (fallback) | Gratuita, sin key |

## Tecnologias

- **Python 3.10+** con type hints
- **tkinter** para la interfaz grafica (incluido con Python)
- **SQLite** para la base de datos local (incluido con Python)
- **requests** para las llamadas HTTP a APIs
- **pytest** para testing
