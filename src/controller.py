"""Controlador principal de VocabLoc.

Este módulo contiene la lógica central de la aplicación. Actúa como
intermediario entre la interfaz gráfica (gui.py) y los datos (database.py
y dictionary_api.py). Su trabajo es:

1. Recibir la palabra del usuario.
2. Buscar primero en la base de datos local (rápido, sin internet).
3. Si no está, buscar en las APIs externas (inglés + español).
4. Devolver un resultado unificado que la GUI pueda mostrar.

Este patrón se llama "Controlador" (de MVC: Modelo-Vista-Controlador).
"""

import logging
# @dataclass: decorador que crea automáticamente __init__, __repr__, etc.
# para clases que solo almacenan datos. Ahorra escribir mucho código repetitivo.
from dataclasses import dataclass
# Enum: clase especial para definir un conjunto fijo de valores con nombre.
# Es como crear constantes agrupadas (ej: WordStatus.EXISTING, WordStatus.NEW).
from enum import Enum
from typing import Optional

from src.database import DatabaseManager
from src.dictionary_api import lookup_spanish, lookup_word
from src.srs import calculate_sm2

logger = logging.getLogger(__name__)


class WordStatus(Enum):
    """Estado de la palabra tras la búsqueda.

    Enum define un conjunto cerrado de opciones posibles:
    - EXISTING: la palabra ya estaba guardada en la base de datos local.
    - NEW: la palabra se encontró en internet pero no estaba guardada.
    - NOT_FOUND: no se encontró ni local ni online.
    """

    EXISTING = "existing"
    NEW = "new"
    NOT_FOUND = "not_found"


# @dataclass genera automáticamente el método __init__ con todos los campos
# listados abajo. Es decir, podemos crear objetos así:
#   resultado = LookupResult(status=WordStatus.NEW, word="hello", definition="...")
# Los campos con valor por defecto (= "") son opcionales al crear el objeto.
@dataclass
class LookupResult:
    """Resultado de la búsqueda de una palabra.

    Es un "contenedor de datos" que agrupa toda la información obtenida
    de una búsqueda para pasarla cómodamente entre funciones.

    Attributes:
        status: Estado de la palabra (EXISTING, NEW o NOT_FOUND).
        word: La palabra normalizada (en minúsculas, sin espacios extra).
        definition: Definición en inglés.
        definition_es: Definición en español.
        phonetic: Fonética (solo para palabras nuevas desde API).
        part_of_speech: Categoría gramatical (solo para palabras nuevas desde API).
        context_sentence: Frase de contexto (solo para palabras existentes).
        review_count: Número de repasos (solo para palabras existentes).
        source_url: URL de origen (solo para palabras existentes).
        date_added: Fecha de alta en formato ISO 8601 (solo para palabras existentes).
        date_modified: Fecha de última modificación en formato ISO 8601 (solo para palabras existentes).
    """

    status: WordStatus
    word: str
    definition: str = ""
    definition_es: str = ""
    phonetic: str = ""
    part_of_speech: str = ""
    context_sentence: str = ""
    review_count: int = 0
    source_url: str = ""
    date_added: str = ""
    date_modified: str = ""


@dataclass
class QuizCard:
    """Tarjeta de repaso para el modo quiz.

    Contiene los datos de una palabra pendiente de repaso y la información
    SRS necesaria para calcular el siguiente intervalo tras la calificación.

    Attributes:
        word: La palabra a repasar.
        definition: Definición en inglés.
        definition_es: Definición en español.
        context_sentence: Frase de contexto.
        ease_factor: Factor de facilidad actual (SM-2).
        srs_interval: Intervalo actual en días (SM-2).
        srs_repetitions: Aciertos consecutivos actuales (SM-2).
        due_count: Número total de palabras pendientes de repaso.
    """

    word: str
    definition: str
    definition_es: str
    context_sentence: str
    ease_factor: float
    srs_interval: int
    srs_repetitions: int
    due_count: int


class Controller:
    """Controlador central de la lógica de negocio.

    Conecta la base de datos local con las APIs externas y decide
    qué hacer según si la palabra ya existe o es nueva.

    Args:
        db: Instancia de DatabaseManager ya inicializada.
    """

    def __init__(self, db: DatabaseManager) -> None:
        # Guardamos la referencia a la base de datos para usarla en los métodos.
        self._db = db

    def lookup(self, text: str) -> LookupResult:
        """Busca una palabra: primero en la DB local, luego en las APIs.

        Flujo de búsqueda (en orden):
          1. Normalizar el texto (minúsculas, sin espacios extra).
          2. Buscar en la base de datos local.
             - Si existe: incrementar contador de repaso y devolver datos guardados.
          3. Si no existe localmente, buscar en APIs de inglés (Wiktionary / Free Dict).
             - Si se encuentra: también buscar definición en español.
          4. Si no se encuentra en ningún sitio: devolver NOT_FOUND.

        Args:
            text: Texto recibido (se normaliza a minúsculas y sin espacios).

        Returns:
            LookupResult con el estado y datos de la palabra.
        """
        # .lower() convierte a minúsculas, .strip() quita espacios al inicio/final.
        word = text.lower().strip()
        if not word:
            logger.debug("Empty input, skipping lookup")
            return LookupResult(status=WordStatus.NOT_FOUND, word="")

        # --- Paso 1: Buscar en la base de datos local ---
        logger.info("Looking up '%s'...", word)
        logger.debug("Step 1: Searching local database for '%s'", word)
        existing = self._db.get_word(word)
        if existing is not None:
            # La palabra ya estaba guardada. Incrementamos el contador de repaso
            # y devolvemos los datos almacenados.
            logger.info("'%s' found in local database (review_count=%s)", word, existing["review_count"])
            self._db.update_review_count(word)

            # Si la definición en español está vacía (ej: palabra guardada antes
            # de añadir esta funcionalidad), intentamos obtenerla ahora.
            definition_es = existing.get("definition_es", "") or ""
            if not definition_es and existing.get("definition"):
                logger.debug("No Spanish definition stored for '%s', fetching...", word)
                definition_es = lookup_spanish(word, existing["definition"])
                # Si se encontró, guardarla en la BD para no volver a buscarla.
                if definition_es:
                    self._db.update_definition_es(word, definition_es)

            # Re-leer la fila actualizada para obtener review_count y
            # date_modified frescos (update_review_count los acaba de escribir).
            refreshed = self._db.get_word(word) or existing

            return LookupResult(
                status=WordStatus.EXISTING,
                word=refreshed["word"],
                definition=refreshed["definition"],
                definition_es=definition_es,
                context_sentence=refreshed.get("context_sentence", ""),
                review_count=refreshed["review_count"],
                source_url=refreshed.get("source_url", ""),
                date_added=refreshed.get("date_added", ""),
                date_modified=refreshed.get("date_modified", ""),
            )

        # --- Paso 2: Buscar en APIs externas (inglés) ---
        logger.debug("Step 2: '%s' not in local DB, querying Free Dictionary API...", word)
        api_result = lookup_word(word)
        if api_result is not None:
            logger.info("'%s' found via API: [%s] %s", word, api_result.get("part_of_speech", ""), api_result["definition"][:60])
            # --- Paso 3: Buscar definición en español ---
            # Se pasa la definición inglesa como respaldo para traducción automática.
            logger.debug("Step 3: Looking up Spanish definition for '%s'", word)
            definition_es = lookup_spanish(word, api_result["definition"])
            return LookupResult(
                status=WordStatus.NEW,
                word=api_result["word"],
                definition=api_result["definition"],
                definition_es=definition_es,
                phonetic=api_result.get("phonetic", ""),
                part_of_speech=api_result.get("part_of_speech", ""),
            )

        # --- Paso 4: No se encontró en ningún sitio ---
        logger.info("'%s' not found in DB or API", word)
        return LookupResult(status=WordStatus.NOT_FOUND, word=word)

    def save_word(
        self,
        word: str,
        definition: str,
        context_sentence: str = "",
        source_url: str = "",
        definition_es: str = "",
    ) -> bool:
        """Guarda una palabra nueva en la base de datos.

        Se llama cuando el usuario pulsa el botón "Save" en la GUI.

        Args:
            word: La palabra a guardar.
            definition: Definición en inglés.
            context_sentence: Frase de contexto opcional.
            source_url: URL de origen opcional.
            definition_es: Definición en español opcional.

        Returns:
            True si se guardó correctamente, False si ya existía o hubo error.
        """
        try:
            logger.info("Saving word '%s' to database", word)
            self._db.add_word(word, definition, context_sentence, source_url,
                              definition_es=definition_es)
            logger.info("Word '%s' saved successfully", word)
            return True
        except Exception as exc:
            # Exception captura cualquier error. Si la palabra ya existe,
            # se lanza IntegrityError (un tipo de Exception).
            logger.warning("Failed to save '%s': %s", word, exc)
            return False

    def update_word(
        self,
        word: str,
        definition: str,
        context_sentence: str = "",
        definition_es: str = "",
    ) -> bool:
        """Actualiza una palabra existente en la base de datos.

        Se llama cuando el usuario edita los campos de una palabra que ya
        estaba guardada y pulsa "Save".

        Args:
            word: La palabra a actualizar.
            definition: Nueva definición en inglés.
            context_sentence: Nueva frase de contexto.
            definition_es: Nueva definición en español.

        Returns:
            True si se actualizó correctamente, False si no existía o hubo error.
        """
        try:
            logger.info("Updating word '%s' in database", word)
            updated = self._db.update_word(word, definition, context_sentence,
                                           definition_es)
            if updated:
                logger.info("Word '%s' updated successfully", word)
            else:
                logger.warning("Word '%s' not found for update", word)
            return updated
        except Exception as exc:
            logger.warning("Failed to update '%s': %s", word, exc)
            return False

    def delete_word(self, word: str) -> bool:
        """Elimina una palabra de la base de datos.

        Se llama cuando el usuario pulsa el botón "Delete" en la GUI.

        Args:
            word: La palabra a eliminar.

        Returns:
            True si se eliminó correctamente, False si no existía.
        """
        logger.info("Deleting word '%s' from database", word)
        deleted = self._db.delete_word(word)
        if deleted:
            logger.info("Word '%s' deleted successfully", word)
        else:
            logger.warning("Word '%s' not found for deletion", word)
        return deleted

    def get_quiz_card(self) -> Optional[QuizCard]:
        """Obtiene la siguiente tarjeta de repaso para el modo quiz.

        Consulta la base de datos para encontrar la palabra más urgente
        de repasar y devuelve sus datos junto con el conteo total de
        palabras pendientes.

        Returns:
            QuizCard con los datos de la tarjeta, o None si no hay pendientes.
        """
        row = self._db.get_next_due_word()
        if row is None:
            logger.debug("No quiz cards due")
            return None
        due_count = self._db.get_due_count()
        logger.info("Quiz card: '%s' (due: %d)", row["word"], due_count)
        return QuizCard(
            word=row["word"],
            definition=row.get("definition", ""),
            definition_es=row.get("definition_es", ""),
            context_sentence=row.get("context_sentence", ""),
            ease_factor=row.get("ease_factor", 2.5),
            srs_interval=row.get("srs_interval", 0),
            srs_repetitions=row.get("srs_repetitions", 0),
            due_count=due_count,
        )

    def rate_quiz_card(self, word: str, quality: int) -> bool:
        """Califica una tarjeta de repaso y actualiza sus datos SRS.

        Lee el estado SRS actual de la palabra, ejecuta el algoritmo SM-2
        con la calificación del usuario, guarda los nuevos valores e
        incrementa el contador de repasos.

        Args:
            word: La palabra calificada.
            quality: Calificación del usuario (1=Again, 3=Hard, 4=Good, 5=Easy).

        Returns:
            True si se actualizó correctamente, False si la palabra no existe.
        """
        row = self._db.get_word(word)
        if row is None:
            logger.warning("Cannot rate '%s': not found in DB", word)
            return False

        # Calcular nuevos parámetros SRS con el algoritmo SM-2.
        result = calculate_sm2(
            quality=quality,
            ease_factor=row.get("ease_factor", 2.5),
            interval=row.get("srs_interval", 0),
            repetitions=row.get("srs_repetitions", 0),
        )
        logger.info(
            "SM-2 for '%s' (q=%d): ef=%.2f, interval=%d, reps=%d, next=%s",
            word, quality, result.ease_factor, result.interval,
            result.repetitions, result.next_review,
        )

        # Guardar los nuevos valores SRS en la base de datos.
        updated = self._db.update_srs_data(
            word, result.ease_factor, result.interval,
            result.repetitions, result.next_review,
        )
        # Incrementar también el contador general de repasos.
        if updated:
            self._db.update_review_count(word)
        return updated

    def get_quiz_card_any(self) -> Optional[QuizCard]:
        """Obtiene una tarjeta de repaso ignorando las fechas de next_review.

        Se usa cuando el usuario pulsa "Quiz Again" para repasar aunque
        no haya palabras vencidas. Devuelve la palabra con la fecha de
        repaso más cercana (o nunca revisada).

        Returns:
            QuizCard con los datos de la tarjeta, o None si la BD está vacía.
        """
        row = self._db.get_next_word_any()
        if row is None:
            logger.debug("No words in database for forced quiz")
            return None
        total = self._db.get_total_word_count()
        logger.info("Quiz card (forced): '%s' (total: %d)", row["word"], total)
        return QuizCard(
            word=row["word"],
            definition=row.get("definition", ""),
            definition_es=row.get("definition_es", ""),
            context_sentence=row.get("context_sentence", ""),
            ease_factor=row.get("ease_factor", 2.5),
            srs_interval=row.get("srs_interval", 0),
            srs_repetitions=row.get("srs_repetitions", 0),
            due_count=total,
        )

    def get_earliest_review_date(self) -> Optional[str]:
        """Obtiene la fecha del próximo repaso programado.

        Returns:
            Fecha ISO del próximo repaso, o None si no hay repasos programados.
        """
        return self._db.get_earliest_review_date()
