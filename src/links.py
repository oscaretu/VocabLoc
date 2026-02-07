"""Generador de enlaces profundos (Deep Links) a diccionarios externos.

Un "Deep Link" es una URL que lleva directamente a la página de búsqueda
de una palabra en un diccionario online, en vez de a la página principal.
Esto permite al usuario pulsar un enlace y ver la palabra directamente
en Linguee, Cambridge o Merriam-Webster sin tener que escribirla de nuevo.

Ejemplo: para la palabra "hello", genera:
  - https://www.linguee.com/english-spanish/search?source=auto&query=hello
  - https://dictionary.cambridge.org/dictionary/english/hello
  - https://www.merriam-webster.com/dictionary/hello
"""

from src.config import CAMBRIDGE_URL, LINGUEE_URL, MERRIAM_WEBSTER_URL


def linguee_url(word: str) -> str:
    """Genera URL de búsqueda en Linguee (diccionario bilingüe inglés-español).

    Args:
        word: La palabra a buscar.

    Returns:
        URL completa de Linguee.
    """
    # .format(word=...) reemplaza {word} en la plantilla URL de config.py
    # por la palabra en minúsculas y sin espacios.
    return LINGUEE_URL.format(word=word.lower().strip())


def cambridge_url(word: str) -> str:
    """Genera URL de búsqueda en Cambridge Dictionary.

    Args:
        word: La palabra a buscar.

    Returns:
        URL completa de Cambridge.
    """
    return CAMBRIDGE_URL.format(word=word.lower().strip())


def merriam_webster_url(word: str) -> str:
    """Genera URL de búsqueda en Merriam-Webster.

    Args:
        word: La palabra a buscar.

    Returns:
        URL completa de Merriam-Webster.
    """
    return MERRIAM_WEBSTER_URL.format(word=word.lower().strip())


def all_links(word: str) -> dict[str, str]:
    """Genera todas las URLs de diccionarios externos de una vez.

    Se usa en app.py para pasar todos los enlaces a la GUI de golpe.

    Args:
        word: La palabra a buscar.

    Returns:
        Diccionario donde la clave es el nombre del diccionario
        y el valor es la URL. Ejemplo:
        {"Linguee": "https://...", "Cambridge": "https://...", ...}
    """
    return {
        "Linguee": linguee_url(word),
        "Cambridge": cambridge_url(word),
        "Merriam-Webster": merriam_webster_url(word),
    }
