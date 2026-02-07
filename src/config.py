"""Módulo de configuración para rutas y constantes de VocabLoc.

Este archivo centraliza todos los valores "fijos" de la aplicación
(rutas de archivos, URLs de APIs, tamaños de ventana, etc.) para que
si necesitas cambiar algo, solo lo modifiques aquí y no en cada archivo.
"""

# 'Path' es una clase de Python que facilita trabajar con rutas de archivos
# y carpetas de forma compatible en Windows, Mac y Linux.
from pathlib import Path

# __file__ es la ruta de ESTE archivo (config.py).
# .resolve() la convierte en ruta absoluta (ej: /home/user/VocabLoc/src/config.py).
# .parent sube un nivel (src/), y .parent.parent sube otro (VocabLoc/).
# Resultado: BASE_DIR apunta a la carpeta raíz del proyecto.
BASE_DIR: Path = Path(__file__).resolve().parent.parent

# El operador '/' en Path une carpetas: BASE_DIR / "vocabloc.db"
# genera algo como /home/user/VocabLoc/vocabloc.db
DB_PATH: Path = BASE_DIR / "vocabloc.db"

# --- APIs de diccionario en inglés ---
# {word} es un placeholder: al usarlo se reemplaza por la palabra real.
# Ejemplo: WIKTIONARY_API_URL.format(word="hello") genera la URL con "hello".
# Wiktionary es la fuente primaria; Free Dictionary API es el respaldo (fallback).
WIKTIONARY_API_URL: str = "https://en.wiktionary.org/api/rest_v1/page/definition/{word}"
DICTIONARY_API_URL: str = "https://api.dictionaryapi.dev/api/v2/entries/en/{word}"
# Cuántos segundos esperar antes de considerar que la API no responde.
API_TIMEOUT_SECONDS: int = 5
# Cuántas veces reintentar si la primera petición falla.
API_MAX_RETRIES: int = 2

# --- APIs para obtener definiciones en español ---
# Wiktionary en español: busca la palabra y devuelve el texto de la página.
# Los parámetros de la URL (?action=query...) le dicen a la API de Wikipedia
# qué datos queremos y en qué formato (JSON).
WIKTIONARY_ES_API_URL: str = (
    "https://es.wiktionary.org/w/api.php"
    "?action=query&titles={word}&prop=extracts&explaintext=1&format=json"
)
# MyMemory: API gratuita de traducción automática (inglés -> español).
# Se usa como respaldo si Wiktionary ES no tiene la palabra.
# {text} se reemplaza por el texto a traducir; langpair=en|es indica el idioma.
MYMEMORY_API_URL: str = (
    "https://api.mymemory.translated.net/get?q={text}&langpair=en|es"
)

# --- URLs de diccionarios externos (se abren en el navegador del usuario) ---
LINGUEE_URL: str = "https://www.linguee.com/english-spanish/search?source=auto&query={word}"
CAMBRIDGE_URL: str = "https://dictionary.cambridge.org/dictionary/english/{word}"
MERRIAM_WEBSTER_URL: str = "https://www.merriam-webster.com/dictionary/{word}"

# Combinación de teclas para activar la aplicación desde cualquier programa.
HOTKEY: str = "ctrl+alt+v"

# Tamaño inicial de la ventana en píxeles (ancho x alto).
WINDOW_WIDTH: int = 450
WINDOW_HEIGHT: int = 500
# Si True, la ventana siempre queda por encima de las demás.
WINDOW_TOPMOST: bool = True
