"""Servicio de consulta a APIs de diccionario externas.

Este módulo se encarga de buscar definiciones de palabras en internet.
Usa varias APIs (servicios web gratuitos) con una estrategia de "fallback":
si la primera fuente falla, prueba con la siguiente.

Flujo para definición en inglés:
  1. Wiktionary (en.wiktionary.org) -- fuente primaria, muy fiable.
  2. Free Dictionary API -- respaldo si Wiktionary no tiene la palabra.

Flujo para definición en español:
  1. Wiktionary ES (es.wiktionary.org) -- busca la sección "Inglés" de la palabra.
  2. MyMemory Translation API -- traduce la definición inglesa como último recurso.

Incluye reintentos automáticos para tolerar inestabilidad de red.
"""

import logging
import re              # 're' = Regular Expressions: patrones para buscar/reemplazar texto.
import socket          # Para configurar conexiones de red (IPv4 vs IPv6).
import time            # Para hacer pausas entre reintentos (time.sleep).
# Optional[X] significa "puede ser X o puede ser None (vacío)".
from typing import Optional

# 'requests' es la librería más popular de Python para hacer peticiones HTTP
# (como cuando un navegador pide una página web, pero desde código).
import requests
from urllib3.util import connection

from src.config import (
    API_MAX_RETRIES,
    API_TIMEOUT_SECONDS,
    DICTIONARY_API_URL,
    MYMEMORY_API_URL,
    WIKTIONARY_API_URL,
    WIKTIONARY_ES_API_URL,
)

logger = logging.getLogger(__name__)

# --- Parche de red para WSL2 ---
# WSL2 (Windows Subsystem for Linux) a veces intenta usar IPv6 pero no puede
# conectarse. Con esta línea forzamos que siempre use IPv4.
# 'lambda' es una función anónima (sin nombre) de una sola línea.
connection.allowed_gai_family = lambda: socket.AF_INET

# Cabecera HTTP que identifica nuestra aplicación. Wikimedia (dueña de
# Wiktionary) exige que todas las peticiones incluyan un User-Agent
# para saber quién las hace y poder contactarnos si hay problemas.
_HEADERS: dict[str, str] = {
    "User-Agent": "VocabLoc/1.0 (personal vocabulary assistant; Python/requests)",
}


# ============================================================================
# FUNCIONES AUXILIARES (empiezan con _ porque son "privadas" del módulo)
# ============================================================================

def _html_to_markdown(text: str) -> str:
    """Convierte HTML básico de Wiktionary a Markdown.

    Wiktionary devuelve definiciones con etiquetas HTML (<b>, <i>, <a>...)
    que no se ven bien en texto plano. Esta función las convierte a
    formato Markdown, que es más legible.

    Ejemplo: "<b>hello</b>" se convierte en "**hello**"

    Args:
        text: Texto con HTML de Wiktionary.

    Returns:
        Texto en formato Markdown.
    """
    md = text
    # re.sub(patrón, reemplazo, texto) busca todas las coincidencias del
    # patrón en el texto y las reemplaza.
    # \1 y \2 son "grupos capturados" del patrón (lo que está entre paréntesis).

    # <b>texto</b> o <strong>texto</strong> -> **texto** (negrita en Markdown)
    md = re.sub(r"<(b|strong)>(.*?)</\1>", r"**\2**", md)
    # <i>texto</i> o <em>texto</em> -> *texto* (cursiva en Markdown)
    md = re.sub(r"<(i|em)>(.*?)</\1>", r"*\2*", md)
    # <a href="...">texto</a> -> texto (eliminar el enlace, dejar solo el texto)
    md = re.sub(r'<a[^>]*>(.*?)</a>', r"\1", md)
    # Eliminar cualquier otra etiqueta HTML restante (<span>, <div>, etc.)
    md = re.sub(r"<[^>]+>", "", md)
    # Reemplazar "entidades HTML" por sus caracteres reales.
    # En HTML, caracteres especiales se escriben con códigos como &amp; (= &).
    md = md.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    md = md.replace("&quot;", '"').replace("&#39;", "'")
    # Reemplazar caracteres Unicode problemáticos (comillas especiales, etc.)
    md = md.replace("\u2019", "'").replace("\u200e", "")
    # strip() elimina espacios/saltos de línea al inicio y final del texto.
    return md.strip()


def _fetch(url: str) -> Optional[requests.Response]:
    """Hace una petición GET a una URL, con reintentos automáticos.

    Si la petición falla (timeout, error de red), espera un poco y
    vuelve a intentarlo hasta agotar el número máximo de reintentos.

    Args:
        url: URL completa a consultar.

    Returns:
        El objeto Response con la respuesta del servidor, o None si falló.
    """
    # range(1, 3) genera [1, 2] si API_MAX_RETRIES es 2.
    for attempt in range(1, API_MAX_RETRIES + 1):
        logger.debug("GET %s (attempt %s/%s, timeout=%ss)",
                      url, attempt, API_MAX_RETRIES, API_TIMEOUT_SECONDS)
        # try/except: intenta ejecutar el código dentro de 'try'.
        # Si ocurre un error, salta al 'except' correspondiente en vez de crashear.
        try:
            # requests.get() hace una petición HTTP GET (pedir datos a un servidor).
            # timeout: si el servidor no responde en X segundos, lanza Timeout.
            response = requests.get(url, timeout=API_TIMEOUT_SECONDS, headers=_HEADERS)
            # raise_for_status() lanza una excepción si el servidor respondió
            # con un código de error (ej: 404 = no encontrado, 500 = error del servidor).
            response.raise_for_status()
            logger.debug("Response: %s (%s bytes)", response.status_code, len(response.content))
            return response
        except requests.Timeout:
            # El servidor tardó demasiado en responder.
            logger.warning("Attempt %s/%s: timeout after %ss",
                           attempt, API_MAX_RETRIES, API_TIMEOUT_SECONDS)
        except requests.ConnectionError as exc:
            # No se pudo conectar (ej: sin internet, servidor caído).
            logger.warning("Attempt %s/%s: connection error: %s", attempt, API_MAX_RETRIES, exc)
        except requests.HTTPError as exc:
            # El servidor respondió pero con un error HTTP.
            status = exc.response.status_code if exc.response is not None else 0
            logger.warning("Attempt %s/%s: HTTP %s for %s", attempt, API_MAX_RETRIES, status, url)
            if status == 404:
                # 404 = "Not Found": la palabra no existe en este diccionario.
                # No tiene sentido reintentar, devolvemos None directamente.
                return None
        except requests.RequestException as exc:
            # Cualquier otro error inesperado de requests.
            logger.warning("Attempt %s/%s: request failed: %s", attempt, API_MAX_RETRIES, exc)
            return None

        # Si aún quedan intentos, esperar un poco antes de reintentar.
        # La espera crece con cada intento (0.5s, 1.0s, ...) para dar tiempo al servidor.
        if attempt < API_MAX_RETRIES:
            wait = attempt * 0.5
            logger.debug("Retrying in %.1fs...", wait)
            time.sleep(wait)

    logger.warning("All %s attempts failed for %s", API_MAX_RETRIES, url)
    return None


# ============================================================================
# BÚSQUEDA DE DEFINICIÓN EN INGLÉS
# ============================================================================

def _lookup_wiktionary(word: str) -> Optional[dict]:
    """Consulta Wiktionary REST API (fuente primaria para definiciones en inglés).

    Args:
        word: La palabra a buscar (en inglés).

    Returns:
        Diccionario con claves 'word', 'phonetic', 'definition' y 'part_of_speech',
        o None si no se encuentra.
    """
    # .format(word=...) reemplaza {word} en la URL por la palabra real.
    url = WIKTIONARY_API_URL.format(word=word.lower().strip())
    logger.info("Querying Wiktionary for '%s'", word)
    response = _fetch(url)
    if response is None:
        return None

    # .json() convierte la respuesta JSON del servidor en un diccionario de Python.
    # JSON es un formato de texto muy usado para intercambiar datos entre programas.
    data = response.json()
    # Wiktionary devuelve las definiciones organizadas por idioma: {"en": [...], "fr": [...]}
    # Solo nos interesan las entradas en inglés ("en").
    entries = data.get("en")
    if not entries:
        logger.debug("No English entries in Wiktionary for '%s'", word)
        return None

    # Recorrer las entradas buscando la primera definición disponible.
    for entry in entries:
        part_of_speech = entry.get("partOfSpeech", "")
        definitions = entry.get("definitions", [])
        if definitions:
            # Tomar la primera definición y convertir su HTML a Markdown.
            raw_def = definitions[0].get("definition", "")
            definition = _html_to_markdown(raw_def)
            if definition:
                logger.debug("Wiktionary result for '%s': [%s] %s",
                             word, part_of_speech, definition[:80])
                return {
                    "word": word,
                    "phonetic": "",
                    "definition": definition,
                    "part_of_speech": part_of_speech.lower(),
                }

    logger.debug("No usable definition in Wiktionary for '%s'", word)
    return None


def _lookup_free_dictionary(word: str) -> Optional[dict]:
    """Consulta Free Dictionary API (respaldo si Wiktionary falla).

    Args:
        word: La palabra a buscar (en inglés).

    Returns:
        Diccionario con claves 'word', 'phonetic', 'definition' y 'part_of_speech',
        o None si no se encuentra.
    """
    url = DICTIONARY_API_URL.format(word=word.lower().strip())
    logger.info("Querying Free Dictionary API for '%s'", word)
    response = _fetch(url)
    if response is None:
        return None

    data = response.json()
    # isinstance() comprueba si 'data' es una lista. La API devuelve una lista
    # de resultados, o un diccionario de error si no encuentra la palabra.
    if not isinstance(data, list) or len(data) == 0:
        logger.debug("Free Dictionary returned empty data for '%s'", word)
        return None

    # Tomar el primer resultado de la lista.
    entry = data[0]
    # Extraer la fonética (pronunciación). Si no está en el campo principal,
    # buscar en la lista de fonéticas alternativas.
    phonetic = entry.get("phonetic", "")
    if not phonetic:
        for p in entry.get("phonetics", []):
            if p.get("text"):
                phonetic = p["text"]
                break  # 'break' sale del bucle for al encontrar la primera fonética.

    # Extraer la primera definición del primer significado disponible.
    definition = ""
    part_of_speech = ""
    for meaning in entry.get("meanings", []):
        defs = meaning.get("definitions", [])
        if defs:
            definition = defs[0].get("definition", "")
            part_of_speech = meaning.get("partOfSpeech", "")
            break

    if not definition:
        logger.debug("No definition from Free Dictionary for '%s'", word)
        return None

    logger.debug("Free Dictionary result for '%s': [%s] %s",
                 word, part_of_speech, definition[:80])
    return {
        "word": entry.get("word", word),
        "phonetic": phonetic,
        "definition": definition,
        "part_of_speech": part_of_speech,
    }


def lookup_word(word: str) -> Optional[dict]:
    """Busca una palabra en APIs externas: Wiktionary primero, luego Free Dictionary.

    Esta es la función principal para obtener la definición en inglés.
    Usa el patrón "fallback": si la primera fuente no tiene la palabra,
    prueba con la segunda.

    Args:
        word: La palabra a buscar (en inglés).

    Returns:
        Diccionario con claves 'word', 'phonetic', 'definition' y 'part_of_speech',
        o None si no se encuentra en ninguna fuente.
    """
    result = _lookup_wiktionary(word)
    if result is not None:
        return result

    logger.debug("Wiktionary failed, trying Free Dictionary API as fallback...")
    return _lookup_free_dictionary(word)


# ============================================================================
# BÚSQUEDA DE DEFINICIÓN EN ESPAÑOL
# ============================================================================

def _lookup_wiktionary_es(word: str) -> Optional[str]:
    """Consulta es.wiktionary.org para obtener la definición en español.

    El Wiktionary en español tiene páginas para palabras en inglés.
    Dentro de cada página, las definiciones están organizadas por idioma
    bajo encabezados como "== Inglés ==". Esta función busca ese encabezado
    y extrae la primera definición numerada (ej: "1 Saludo informal").

    Args:
        word: La palabra en inglés a buscar.

    Returns:
        Definición en español (string), o None si no se encuentra.
    """
    url = WIKTIONARY_ES_API_URL.format(word=word.lower().strip())
    logger.info("Querying es.wiktionary.org for '%s'", word)
    response = _fetch(url)
    if response is None:
        return None

    data = response.json()
    # La API de Wikipedia devuelve las páginas dentro de query -> pages.
    # Cada página tiene un ID numérico como clave. Si es "-1", no existe.
    # .get("query", {}) devuelve el valor de "query", o un dict vacío si no existe.
    # Esto evita errores si la respuesta no tiene la estructura esperada.
    pages = data.get("query", {}).get("pages", {})
    # .items() devuelve pares (clave, valor) del diccionario para recorrerlos.
    for page_id, page in pages.items():
        if page_id == "-1":
            # ID "-1" significa que la página no existe en es.wiktionary.
            logger.debug("No page in es.wiktionary for '%s'", word)
            return None
        # "extract" contiene el texto completo de la página en texto plano.
        extract = page.get("extract", "")
        if not extract:
            return None

        # --- Buscar la sección "== Inglés ==" dentro del texto ---
        # re.search() busca un patrón dentro de un texto.
        # \s* = cero o más espacios.
        # (.*?) = captura todo el contenido de la sección (grupo 1).
        # (?:\n==\s*[^=]|\Z) = hasta el siguiente encabezado == o fin del texto.
        # re.DOTALL hace que '.' también coincida con saltos de línea.
        english_match = re.search(
            r"==\s*Inglés\s*==\s*\n(.*?)(?:\n==\s*[^=]|\Z)",
            extract,
            re.DOTALL,
        )
        if not english_match:
            logger.debug("No '== Inglés ==' section for '%s'", word)
            return None

        # .group(1) extrae el texto capturado por el primer grupo de paréntesis.
        section = english_match.group(1)
        # Buscar líneas que empiezan con un número seguido de la definición.
        # ^\d+\s+(.+) = inicio de línea + número + espacios + texto de la definición.
        # re.MULTILINE hace que ^ coincida con el inicio de cada línea, no solo del texto.
        def_match = re.search(r"^\d+\s+(.+)", section, re.MULTILINE)
        if def_match:
            definition = def_match.group(1).strip()
            # Limpiar referencias bibliográficas tipo "[1]", "[2]", etc.
            definition = re.sub(r"\[\d+\]", "", definition).strip()
            if definition:
                logger.debug("es.wiktionary result for '%s': %s", word, definition[:80])
                return definition

    logger.debug("No usable Spanish definition in es.wiktionary for '%s'", word)
    return None


def _translate_definition(text: str) -> Optional[str]:
    """Traduce texto de inglés a español usando MyMemory Translation API.

    MyMemory es un servicio gratuito de traducción automática. Se usa como
    último recurso cuando Wiktionary ES no tiene la palabra.

    Args:
        text: Texto en inglés a traducir.

    Returns:
        Traducción en español, o None si falla.
    """
    # Limitar a 500 caracteres para no exceder el límite de la API gratuita.
    # La expresión "a if condición else b" es un condicional en una línea.
    truncated = text[:500] if len(text) > 500 else text
    # requests.utils.quote() codifica caracteres especiales para que sean
    # seguros en una URL (ej: espacios se convierten en %20).
    url = MYMEMORY_API_URL.format(text=requests.utils.quote(truncated))
    logger.info("Translating via MyMemory: '%s'", truncated[:60])
    response = _fetch(url)
    if response is None:
        return None

    data = response.json()
    # La API devuelve: {"responseData": {"translatedText": "..."}, ...}
    # Usamos .get() encadenado para navegar sin riesgo de error si falta alguna clave.
    translated = data.get("responseData", {}).get("translatedText", "")
    if not translated:
        logger.debug("MyMemory returned empty translation")
        return None

    logger.debug("MyMemory translation: %s", translated[:80])
    return translated


def lookup_spanish(word: str, english_definition: str = "") -> str:
    """Obtiene la definición en español: primero Wiktionary ES, luego traduce.

    Esta es la función principal para obtener la definición en español.
    Estrategia de fallback:
      1. Busca en es.wiktionary.org (definición nativa en español).
      2. Si no encuentra, traduce la definición inglesa con MyMemory.

    Args:
        word: La palabra en inglés.
        english_definition: Definición en inglés para traducir como fallback.

    Returns:
        Definición en español, o cadena vacía ("") si no se pudo obtener.
    """
    # Intentar con Wiktionary ES primero (mejor calidad).
    result = _lookup_wiktionary_es(word)
    if result:
        return result

    # Si Wiktionary ES no tiene la palabra, traducir la definición inglesa.
    if english_definition:
        logger.debug("Wiktionary ES failed for '%s', translating definition...", word)
        translated = _translate_definition(english_definition)
        if translated:
            return translated

    logger.debug("No Spanish definition available for '%s'", word)
    return ""
