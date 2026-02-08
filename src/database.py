"""Capa de persistencia SQLite para VocabLoc.

Gestiona la tabla 'vocabulary' con operaciones CRUD
(Create, Read, Update, Delete) para almacenar y recuperar
palabras de vocabulario en un archivo de base de datos local.

SQLite es una base de datos que se guarda en un solo archivo
(vocabloc.db) y no necesita instalar ningún servidor.
"""

import logging
import sqlite3          # Módulo incluido en Python para trabajar con bases de datos SQLite.
from datetime import datetime  # Para obtener la fecha/hora actual al guardar palabras.
from pathlib import Path
# Optional[X] significa que el valor puede ser de tipo X o puede ser None (vacío).
from typing import Optional

from src.config import DB_PATH

# Logger: sistema de mensajes para depuración. Imprime mensajes en consola
# cuando se activa el modo --log, útil para saber qué está haciendo el programa.
logger = logging.getLogger(__name__)


class DatabaseManager:
    """Gestiona la conexión y operaciones CRUD sobre la base de datos SQLite.

    Una "clase" es como un molde: define qué datos tiene (atributos) y qué
    puede hacer (métodos). Cada vez que escribimos DatabaseManager() creamos
    un "objeto" concreto a partir de ese molde.

    Args:
        db_path: Ruta al archivo de base de datos. Por defecto usa DB_PATH de config.
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        # __init__ se ejecuta automáticamente al crear un objeto DatabaseManager().
        # 'self' es una referencia al propio objeto (como "yo mismo").
        # Los atributos que empiezan con _ son "privados": solo se usan dentro de la clase.

        # Si no se pasa db_path, usa la ruta por defecto de config.py.
        # El operador 'or' devuelve el primer valor que no sea None/vacío.
        self._db_path = str(db_path or DB_PATH)
        # La conexión empieza como None; se crea la primera vez que se necesite.
        self._conn: Optional[sqlite3.Connection] = None
        logger.debug("DatabaseManager initialized with db_path=%s", self._db_path)

    def _get_connection(self) -> sqlite3.Connection:
        """Obtiene o crea la conexión a la base de datos.

        Usa el patrón "lazy initialization": solo abre la conexión la primera
        vez que se necesita, y la reutiliza en llamadas posteriores.

        Returns:
            Conexión activa a SQLite.
        """
        if self._conn is None:
            # sqlite3.connect() abre (o crea) el archivo de base de datos.
            self._conn = sqlite3.connect(self._db_path)
            # row_factory = sqlite3.Row permite acceder a las columnas por nombre
            # (ej: row["word"]) en vez de solo por posición (ej: row[1]).
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def init_db(self) -> None:
        """Crea la tabla 'vocabulary' si no existe y aplica migraciones.

        Una "tabla" en SQL es como una hoja de cálculo: tiene columnas con
        nombres y filas con datos. Cada palabra guardada ocupa una fila.

        "CREATE TABLE IF NOT EXISTS" solo crea la tabla si aún no existe,
        así que es seguro llamar a este método muchas veces.

        Schema (estructura de la tabla):
            - id: Número único auto-incremental (lo asigna SQLite solo).
            - word: La palabra en inglés (UNIQUE = no puede repetirse).
            - definition: Definición en inglés.
            - definition_es: Definición en español.
            - context_sentence: Frase de ejemplo donde se usó la palabra.
            - source_url: URL de donde se obtuvo la palabra.
            - date_added: Fecha y hora en que se guardó (formato ISO).
            - review_count: Cuántas veces se ha repasado (empieza en 0).
        """
        conn = self._get_connection()
        sql = ("CREATE TABLE IF NOT EXISTS vocabulary ("
               "id INTEGER PRIMARY KEY AUTOINCREMENT, "
               "word TEXT UNIQUE NOT NULL, "
               "definition TEXT, "
               "definition_es TEXT, "
               "context_sentence TEXT, "
               "source_url TEXT, "
               "date_added TEXT NOT NULL, "
               "review_count INTEGER DEFAULT 0)")
        logger.debug("SQL: %s", sql)
        # execute() envía el comando SQL a la base de datos.
        conn.execute(sql)
        # commit() confirma los cambios para que se guarden permanentemente.
        conn.commit()

        # --- Migración para bases de datos antiguas ---
        # Si el usuario ya tenía una BD sin la columna 'definition_es',
        # ALTER TABLE la añade. Si ya existe, SQLite lanza un error que
        # capturamos con try/except para ignorarlo silenciosamente.
        try:
            conn.execute("ALTER TABLE vocabulary ADD COLUMN definition_es TEXT")
            conn.commit()
            logger.debug("Migration: added 'definition_es' column")
        except sqlite3.OperationalError:
            # sqlite3.OperationalError se lanza si la columna ya existe.
            # 'pass' significa "no hacer nada", simplemente continuar.
            pass

        # Migración: añadir columna 'date_modified' para registrar
        # cuándo se editó por última vez una palabra.
        try:
            conn.execute("ALTER TABLE vocabulary ADD COLUMN date_modified TEXT")
            conn.commit()
            logger.debug("Migration: added 'date_modified' column")
        except sqlite3.OperationalError:
            pass

        # --- Migraciones SRS (repetición espaciada) ---
        # Estas columnas almacenan el estado del algoritmo SM-2 para cada palabra.
        # ease_factor: factor de facilidad (2.5 = valor por defecto SM-2).
        # srs_interval: días hasta el próximo repaso.
        # srs_repetitions: aciertos consecutivos (se resetea a 0 con un fallo).
        # next_review: fecha ISO del próximo repaso (NULL = nunca revisada).
        srs_columns = [
            ("ease_factor", "REAL DEFAULT 2.5"),
            ("srs_interval", "INTEGER DEFAULT 0"),
            ("srs_repetitions", "INTEGER DEFAULT 0"),
            ("next_review", "TEXT"),
        ]
        for col_name, col_type in srs_columns:
            try:
                conn.execute(f"ALTER TABLE vocabulary ADD COLUMN {col_name} {col_type}")
                conn.commit()
                logger.debug("Migration: added '%s' column", col_name)
            except sqlite3.OperationalError:
                pass

        logger.debug("Table 'vocabulary' ready")

    def add_word(
        self,
        word: str,
        definition: str,
        context_sentence: str = "",
        source_url: str = "",
        definition_es: str = "",
    ) -> int:
        """Añade una palabra nueva a la base de datos.

        Args:
            word: La palabra a guardar (se almacena en minúsculas).
            definition: Definición de la palabra.
            context_sentence: Frase de contexto opcional.
            source_url: URL de origen opcional.
            definition_es: Definición en español opcional.

        Returns:
            El id de la fila insertada (un número entero).

        Raises:
            sqlite3.IntegrityError: Si la palabra ya existe (por la restricción UNIQUE).
        """
        conn = self._get_connection()
        # Normalizar: convertir a minúsculas y quitar espacios al inicio/final.
        # Así "Hello " y "hello" se tratan como la misma palabra.
        normalized = word.lower().strip()
        # Los '?' son placeholders de seguridad: SQLite reemplaza cada '?' por
        # el valor correspondiente de 'params'. Esto previene inyección SQL
        # (un tipo de ataque donde alguien mete código malicioso en el texto).
        sql = ("INSERT INTO vocabulary "
               "(word, definition, definition_es, context_sentence, source_url, "
               "date_added, date_modified) "
               "VALUES (?, ?, ?, ?, ?, ?, ?)")
        # datetime.now().isoformat() genera la fecha actual como texto,
        # por ejemplo: "2026-02-07T14:30:00.123456"
        # La primera vez, date_modified es igual a date_added.
        now = datetime.now().isoformat()
        params = (normalized, definition, definition_es, context_sentence,
                  source_url, now, now)
        logger.debug("SQL: %s | params: %s", sql, params)
        cursor = conn.execute(sql, params)
        # commit() graba los cambios en el archivo de la base de datos.
        conn.commit()
        # lastrowid es el id que SQLite asignó automáticamente a la nueva fila.
        logger.debug("Word '%s' inserted with id=%s", normalized, cursor.lastrowid)
        return cursor.lastrowid  # type: ignore[return-value]

    def get_word(self, word: str) -> Optional[dict]:
        """Busca una palabra en la base de datos.

        Args:
            word: La palabra a buscar.

        Returns:
            Un diccionario con los datos de la palabra (ej: {"word": "hello",
            "definition": "A greeting", ...}), o None si no existe.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        # WHERE word = ? filtra solo la fila cuya columna 'word' coincida.
        sql = "SELECT * FROM vocabulary WHERE word = ?"
        logger.debug("SQL: %s | params: ('%s',)", sql, normalized)
        cursor = conn.execute(sql, (normalized,))
        # fetchone() devuelve la primera fila encontrada, o None si no hay ninguna.
        row = cursor.fetchone()
        if row is None:
            logger.debug("Word '%s' not found in database", normalized)
            return None
        logger.debug("Word '%s' found: review_count=%s", normalized, row["review_count"])
        # dict(row) convierte la fila de SQLite en un diccionario de Python
        # para que sea más fácil de usar (ej: result["definition"]).
        return dict(row)

    def delete_word(self, word: str) -> bool:
        """Elimina una palabra de la base de datos.

        Args:
            word: La palabra a eliminar.

        Returns:
            True si se eliminó, False si la palabra no existía.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        sql = "DELETE FROM vocabulary WHERE word = ?"
        logger.debug("SQL: %s | params: ('%s',)", sql, normalized)
        cursor = conn.execute(sql, (normalized,))
        conn.commit()
        deleted = cursor.rowcount > 0
        logger.debug("Delete '%s': %s", normalized, "OK" if deleted else "not found")
        return deleted

    def update_word(
        self,
        word: str,
        definition: str,
        context_sentence: str = "",
        definition_es: str = "",
    ) -> bool:
        """Actualiza la definición, contexto y definición ES de una palabra existente.

        Se usa cuando el usuario edita los campos de una palabra que ya estaba
        guardada y pulsa "Save" para persistir los cambios.

        Args:
            word: La palabra cuya entrada se actualiza.
            definition: Nueva definición en inglés.
            context_sentence: Nueva frase de contexto.
            definition_es: Nueva definición en español.

        Returns:
            True si se actualizó la fila, False si la palabra no existe.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        sql = ("UPDATE vocabulary SET definition = ?, definition_es = ?, "
               "context_sentence = ?, date_modified = ? WHERE word = ?")
        params = (definition, definition_es, context_sentence,
                  datetime.now().isoformat(), normalized)
        logger.debug("SQL: %s | params: %s", sql, params)
        cursor = conn.execute(sql, params)
        conn.commit()
        updated = cursor.rowcount > 0
        logger.debug("Update word '%s': %s", normalized, "OK" if updated else "not found")
        return updated

    def update_definition_es(self, word: str, definition_es: str) -> bool:
        """Actualiza la definición en español de una palabra existente.

        Se usa cuando una palabra ya estaba guardada pero no tenía definición
        en español (por ejemplo, fue guardada antes de añadir esa funcionalidad).

        Args:
            word: La palabra cuya definición en español se actualiza.
            definition_es: La nueva definición en español.

        Returns:
            True si se actualizó la fila, False si la palabra no existe.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        sql = "UPDATE vocabulary SET definition_es = ?, date_modified = ? WHERE word = ?"
        now = datetime.now().isoformat()
        logger.debug("SQL: %s | params: ('%s', '%s', '%s')", sql, definition_es[:40], now, normalized)
        cursor = conn.execute(sql, (definition_es, now, normalized))
        conn.commit()
        updated = cursor.rowcount > 0
        logger.debug("definition_es update for '%s': %s", normalized, "OK" if updated else "not found")
        return updated

    def update_review_count(self, word: str) -> bool:
        """Incrementa en 1 el contador de repaso de una palabra.

        Se llama cada vez que el usuario busca una palabra que ya tenía guardada,
        para llevar un registro de cuántas veces la ha repasado.

        Args:
            word: La palabra cuyo contador se incrementa.

        Returns:
            True si se actualizó la fila, False si la palabra no existe.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        # SET review_count = review_count + 1 incrementa el valor actual en 1.
        # También actualiza date_modified para registrar cuándo se repasó.
        sql = ("UPDATE vocabulary SET review_count = review_count + 1, "
               "date_modified = ? WHERE word = ?")
        now = datetime.now().isoformat()
        logger.debug("SQL: %s | params: ('%s', '%s')", sql, now, normalized)
        cursor = conn.execute(sql, (now, normalized))
        conn.commit()
        # rowcount indica cuántas filas se modificaron. Si es 0, la palabra no existía.
        updated = cursor.rowcount > 0
        logger.debug("Review count update for '%s': %s", normalized, "OK" if updated else "not found")
        return updated

    def get_all_words(self) -> list[dict]:
        """Devuelve todas las palabras almacenadas, ordenadas por fecha (más recientes primero).

        Se usa en export.py para exportar toda la base de datos.

        Returns:
            Lista de diccionarios, donde cada diccionario es una palabra.
        """
        conn = self._get_connection()
        # ORDER BY date_added DESC ordena de más reciente a más antigua.
        cursor = conn.execute("SELECT * FROM vocabulary ORDER BY date_added DESC")
        # "List comprehension": forma compacta de crear una lista.
        # Equivale a: lista = []; for row in filas: lista.append(dict(row))
        return [dict(row) for row in cursor.fetchall()]

    def get_next_due_word(self) -> Optional[dict]:
        """Obtiene la siguiente palabra pendiente de repaso SRS.

        Prioridad:
          1. Palabras nunca revisadas (next_review IS NULL), ordenadas por
             fecha de alta (las más antiguas primero).
          2. Palabras cuyo next_review ya pasó (las más vencidas primero).

        Se excluyen las palabras cuyo next_review está en el futuro
        (aún no toca repasarlas).

        Returns:
            Diccionario con los datos de la palabra, o None si no hay pendientes.
        """
        conn = self._get_connection()
        now = datetime.now().isoformat()
        # UNION ALL combina dos consultas: primero las nunca revisadas,
        # luego las vencidas. LIMIT 1 devuelve solo la primera.
        sql = (
            "SELECT * FROM vocabulary WHERE next_review IS NULL "
            "ORDER BY date_added ASC LIMIT 1"
        )
        logger.debug("SQL (due NULL): %s", sql)
        cursor = conn.execute(sql)
        row = cursor.fetchone()
        if row is not None:
            logger.debug("Next due word (never reviewed): '%s'", row["word"])
            return dict(row)

        # Si no hay palabras sin revisar, buscar las vencidas.
        sql_due = (
            "SELECT * FROM vocabulary WHERE next_review <= ? "
            "ORDER BY next_review ASC LIMIT 1"
        )
        logger.debug("SQL (due overdue): %s | params: ('%s',)", sql_due, now)
        cursor = conn.execute(sql_due, (now,))
        row = cursor.fetchone()
        if row is not None:
            logger.debug("Next due word (overdue): '%s'", row["word"])
            return dict(row)

        logger.debug("No due words found")
        return None

    def update_srs_data(
        self,
        word: str,
        ease_factor: float,
        srs_interval: int,
        srs_repetitions: int,
        next_review: str,
    ) -> bool:
        """Actualiza los datos SRS de una palabra tras calificar un repaso.

        Args:
            word: La palabra a actualizar.
            ease_factor: Nuevo factor de facilidad.
            srs_interval: Nuevo intervalo en días.
            srs_repetitions: Nuevo contador de aciertos consecutivos.
            next_review: Fecha ISO del próximo repaso.

        Returns:
            True si se actualizó, False si la palabra no existe.
        """
        conn = self._get_connection()
        normalized = word.lower().strip()
        sql = ("UPDATE vocabulary SET ease_factor = ?, srs_interval = ?, "
               "srs_repetitions = ?, next_review = ?, date_modified = ? "
               "WHERE word = ?")
        now = datetime.now().isoformat()
        params = (ease_factor, srs_interval, srs_repetitions, next_review,
                  now, normalized)
        logger.debug("SQL: %s | params: %s", sql, params)
        cursor = conn.execute(sql, params)
        conn.commit()
        updated = cursor.rowcount > 0
        logger.debug("SRS update for '%s': %s", normalized, "OK" if updated else "not found")
        return updated

    def get_due_count(self) -> int:
        """Cuenta cuántas palabras están pendientes de repaso.

        Incluye palabras nunca revisadas (next_review IS NULL) y
        palabras cuyo next_review ya pasó.

        Returns:
            Número de palabras pendientes de repaso.
        """
        conn = self._get_connection()
        now = datetime.now().isoformat()
        sql = ("SELECT COUNT(*) FROM vocabulary "
               "WHERE next_review IS NULL OR next_review <= ?")
        logger.debug("SQL: %s | params: ('%s',)", sql, now)
        cursor = conn.execute(sql, (now,))
        count = cursor.fetchone()[0]
        logger.debug("Due count: %d", count)
        return count

    def get_next_word_any(self) -> Optional[dict]:
        """Obtiene una palabra para repaso ignorando la fecha de next_review.

        Se usa en el modo "Quiz Again" cuando el usuario quiere repasar
        aunque no haya palabras vencidas. Prioriza las más vencidas primero,
        luego las que tienen next_review más cercano.

        Returns:
            Diccionario con los datos de la palabra, o None si la BD está vacía.
        """
        conn = self._get_connection()
        # Ordenar por next_review ASC: primero NULL (nunca revisadas),
        # luego las más vencidas, luego las más próximas.
        sql = "SELECT * FROM vocabulary ORDER BY next_review ASC LIMIT 1"
        logger.debug("SQL (any word): %s", sql)
        cursor = conn.execute(sql)
        row = cursor.fetchone()
        if row is not None:
            logger.debug("Next word (any): '%s'", row["word"])
            return dict(row)
        logger.debug("No words in database")
        return None

    def get_earliest_review_date(self) -> Optional[str]:
        """Obtiene la fecha de repaso más cercana entre todas las palabras.

        Solo considera palabras con next_review en el futuro (ya programadas).
        Se usa para mostrar al usuario cuándo será su próximo repaso.

        Returns:
            Fecha ISO del próximo repaso, o None si no hay palabras programadas.
        """
        conn = self._get_connection()
        now = datetime.now().isoformat()
        sql = ("SELECT MIN(next_review) FROM vocabulary "
               "WHERE next_review IS NOT NULL AND next_review > ?")
        logger.debug("SQL: %s | params: ('%s',)", sql, now)
        cursor = conn.execute(sql, (now,))
        row = cursor.fetchone()
        result = row[0] if row else None
        logger.debug("Earliest review date: %s", result)
        return result

    def get_total_word_count(self) -> int:
        """Cuenta el número total de palabras en la base de datos.

        Returns:
            Número total de palabras.
        """
        conn = self._get_connection()
        cursor = conn.execute("SELECT COUNT(*) FROM vocabulary")
        return cursor.fetchone()[0]

    def search_words_by_prefix(self, prefix: str, limit: int = 10) -> list[str]:
        """Busca palabras que empiecen por un prefijo dado.

        Se usa para el autocompletado: mientras el usuario escribe en el
        campo de búsqueda, se muestran sugerencias de palabras ya guardadas
        que coincidan con lo escrito hasta el momento.

        Args:
            prefix: Texto con el que deben empezar las palabras (ej: "hel").
            limit: Número máximo de resultados a devolver (por defecto 10).

        Returns:
            Lista de palabras (strings) que empiezan por el prefijo,
            ordenadas alfabéticamente. Lista vacía si no hay coincidencias.
        """
        conn = self._get_connection()
        # Normalizar: convertir a minúsculas y quitar espacios.
        normalized = prefix.lower().strip()
        if not normalized:
            return []
        # LIKE con patrón 'prefijo%' busca palabras que empiecen por el prefijo.
        # El '%' es un comodín que coincide con cualquier secuencia de caracteres.
        sql = "SELECT word FROM vocabulary WHERE word LIKE ? ORDER BY word LIMIT ?"
        params = (f"{normalized}%", limit)
        logger.debug("SQL: %s | params: %s", sql, params)
        cursor = conn.execute(sql, params)
        # Extraer solo la columna 'word' de cada fila y devolver como lista.
        return [row["word"] for row in cursor.fetchall()]

    def close(self) -> None:
        """Cierra la conexión a la base de datos.

        Es buena práctica cerrar la conexión al terminar, para liberar
        recursos del sistema operativo.
        """
        if self._conn is not None:
            self._conn.close()
            self._conn = None
