"""Tests para la capa de persistencia (DatabaseManager).

Este archivo contiene pruebas automatizadas (tests) que verifican que
la base de datos funciona correctamente. Se ejecutan con el comando:
  python -m pytest tests/ -v

pytest es un framework de testing que:
  1. Descubre automáticamente los archivos que empiezan por "test_".
  2. Ejecuta todas las funciones que empiezan por "test_".
  3. Muestra un resumen: cuántos tests pasaron y cuántos fallaron.

Cada test es independiente: usa su propia base de datos temporal que
se crea y destruye automáticamente (gracias al fixture 'db').
"""

import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

# pytest: framework de testing para Python. Proporciona 'assert' mejorados,
# fixtures (funciones de preparación), y detección automática de tests.
import pytest

from src.database import DatabaseManager


# @pytest.fixture: un "fixture" es una función que prepara datos de prueba.
# Cuando un test tiene un parámetro llamado 'db', pytest automáticamente
# ejecuta este fixture y pasa el resultado al test.
@pytest.fixture
def db(tmp_path: Path) -> DatabaseManager:
    """Crea un DatabaseManager con base de datos temporal.

    tmp_path es un fixture de pytest que proporciona un directorio temporal
    único para cada test. La base de datos se crea ahí y se elimina
    automáticamente al terminar el test.

    Args:
        tmp_path: Directorio temporal proporcionado por pytest.

    Returns:
        Instancia de DatabaseManager inicializada y lista para usar.
    """
    manager = DatabaseManager(db_path=tmp_path / "test.db")
    manager.init_db()  # Crear la tabla 'vocabulary'.
    return manager


class TestAddAndGetWord:
    """Verifica que se puede guardar y recuperar una palabra.

    Agrupa varios tests relacionados en una clase. pytest ejecuta todos
    los métodos que empiezan con "test_" dentro de la clase.
    """

    def test_add_and_retrieve_word(self, db: DatabaseManager) -> None:
        """Guardar una palabra y recuperarla debe devolver los mismos datos."""
        word_id = db.add_word("hello", "A greeting", context_sentence="Hello world!")
        # 'assert' verifica que una condición es verdadera.
        # Si falla, pytest muestra un error detallado con los valores reales.
        assert word_id is not None

        result = db.get_word("hello")
        assert result is not None
        assert result["word"] == "hello"
        assert result["definition"] == "A greeting"
        assert result["context_sentence"] == "Hello world!"
        assert result["review_count"] == 0  # Recién creada, sin repasos.

    def test_word_stored_lowercase(self, db: DatabaseManager) -> None:
        """Las palabras se guardan en minúsculas aunque se escriban con mayúsculas."""
        db.add_word("Hello", "A greeting")  # Guardar con "H" mayúscula.
        result = db.get_word("hello")        # Buscar en minúsculas.
        assert result is not None
        assert result["word"] == "hello"     # Se almacenó en minúsculas.

    def test_lookup_case_insensitive(self, db: DatabaseManager) -> None:
        """Buscar una palabra debe funcionar sin importar mayúsculas/minúsculas."""
        db.add_word("world", "The earth")
        result = db.get_word("World")  # Buscar con "W" mayúscula.
        assert result is not None
        assert result["word"] == "world"

    def test_get_nonexistent_word_returns_none(self, db: DatabaseManager) -> None:
        """Buscar una palabra que no existe debe devolver None."""
        result = db.get_word("nonexistent")
        assert result is None


class TestDuplicateWord:
    """Verifica que no se permiten palabras duplicadas.

    La columna 'word' tiene restricción UNIQUE, así que intentar
    insertar la misma palabra dos veces debe dar error.
    """

    def test_duplicate_word_raises_integrity_error(self, db: DatabaseManager) -> None:
        """Intentar guardar la misma palabra dos veces debe lanzar IntegrityError."""
        db.add_word("duplicate", "First definition")
        # pytest.raises() verifica que el código dentro del 'with' lanza
        # el error especificado. Si NO lo lanza, el test falla.
        with pytest.raises(sqlite3.IntegrityError):
            db.add_word("duplicate", "Second definition")

    def test_duplicate_word_case_insensitive(self, db: DatabaseManager) -> None:
        """'test' y 'TEST' son la misma palabra (ambas se normalizan a 'test')."""
        db.add_word("test", "A test")
        with pytest.raises(sqlite3.IntegrityError):
            db.add_word("TEST", "Another test")


class TestUpdateReviewCount:
    """Verifica el incremento del contador de repaso."""

    def test_increment_review_count(self, db: DatabaseManager) -> None:
        """Incrementar el contador una vez debe poner review_count en 1."""
        db.add_word("review", "To review")
        assert db.update_review_count("review") is True  # True = se actualizó.

        result = db.get_word("review")
        assert result is not None
        assert result["review_count"] == 1

    def test_multiple_increments(self, db: DatabaseManager) -> None:
        """Incrementar 5 veces debe poner review_count en 5."""
        db.add_word("practice", "To practice")
        # range(5) genera [0, 1, 2, 3, 4]. '_' indica que no usamos el valor.
        for _ in range(5):
            db.update_review_count("practice")

        result = db.get_word("practice")
        assert result is not None
        assert result["review_count"] == 5

    def test_update_nonexistent_word_returns_false(self, db: DatabaseManager) -> None:
        """Intentar incrementar una palabra que no existe debe devolver False."""
        assert db.update_review_count("ghost") is False


class TestDateModified:
    """Verifica que date_modified se gestiona correctamente."""

    def test_add_word_sets_date_modified(self, db: DatabaseManager) -> None:
        """Al añadir una palabra, date_modified debe tener el mismo valor que date_added."""
        db.add_word("fresh", "Brand new")
        result = db.get_word("fresh")
        assert result is not None
        assert result["date_added"] is not None
        assert result["date_modified"] is not None
        # La primera vez, ambas fechas son iguales.
        assert result["date_modified"] == result["date_added"]

    def test_update_word_changes_date_modified(self, db: DatabaseManager) -> None:
        """Al actualizar una palabra, date_modified debe ser posterior a date_added."""
        db.add_word("evolve", "To develop gradually")
        original = db.get_word("evolve")
        assert original is not None
        original_modified = original["date_modified"]

        # Pequeña pausa para garantizar que el timestamp cambie.
        time.sleep(0.05)
        db.update_word("evolve", "To change over time", context_sentence="Species evolve.")

        updated = db.get_word("evolve")
        assert updated is not None
        # date_modified debe haber cambiado a un valor posterior.
        assert updated["date_modified"] > original_modified
        # date_added no debe cambiar nunca.
        assert updated["date_added"] == original["date_added"]


class TestSRSData:
    """Verifica que las columnas SRS tienen valores por defecto correctos."""

    def test_add_word_has_srs_defaults(self, db: DatabaseManager) -> None:
        """Al añadir una palabra, los campos SRS deben tener valores por defecto."""
        db.add_word("neuron", "A nerve cell")
        result = db.get_word("neuron")
        assert result is not None
        assert result["ease_factor"] == 2.5
        assert result["srs_interval"] == 0
        assert result["srs_repetitions"] == 0
        assert result["next_review"] is None


class TestGetNextDueWord:
    """Verifica la selección de la próxima palabra para repaso."""

    def test_none_when_empty(self, db: DatabaseManager) -> None:
        """Si la BD está vacía, debe devolver None."""
        assert db.get_next_due_word() is None

    def test_returns_null_first(self, db: DatabaseManager) -> None:
        """Palabras nunca revisadas (next_review=NULL) tienen prioridad."""
        db.add_word("alpha", "First letter")
        result = db.get_next_due_word()
        assert result is not None
        assert result["word"] == "alpha"

    def test_returns_most_overdue(self, db: DatabaseManager) -> None:
        """Entre palabras vencidas, devuelve la más vencida (next_review más antiguo)."""
        db.add_word("old", "Ancient")
        db.add_word("new", "Recent")
        # Poner ambas como vencidas, pero "old" más vencida.
        past_old = (datetime.now() - timedelta(days=5)).isoformat()
        past_new = (datetime.now() - timedelta(days=1)).isoformat()
        db.update_srs_data("old", 2.5, 1, 1, past_old)
        db.update_srs_data("new", 2.5, 1, 1, past_new)
        result = db.get_next_due_word()
        assert result is not None
        assert result["word"] == "old"

    def test_ignores_future(self, db: DatabaseManager) -> None:
        """Palabras con next_review en el futuro no deben aparecer."""
        db.add_word("future", "Tomorrow")
        future = (datetime.now() + timedelta(days=10)).isoformat()
        db.update_srs_data("future", 2.5, 6, 2, future)
        assert db.get_next_due_word() is None


class TestUpdateSRSData:
    """Verifica la actualización de datos SRS."""

    def test_updates_all_srs_fields(self, db: DatabaseManager) -> None:
        """update_srs_data debe actualizar los 4 campos SRS."""
        db.add_word("quiz", "A test")
        next_rev = (datetime.now() + timedelta(days=6)).isoformat()
        assert db.update_srs_data("quiz", 2.6, 6, 2, next_rev) is True

        result = db.get_word("quiz")
        assert result is not None
        assert result["ease_factor"] == 2.6
        assert result["srs_interval"] == 6
        assert result["srs_repetitions"] == 2
        assert result["next_review"] == next_rev

    def test_returns_false_if_not_exists(self, db: DatabaseManager) -> None:
        """update_srs_data debe devolver False si la palabra no existe."""
        assert db.update_srs_data("ghost", 2.5, 1, 1, "2026-01-01") is False


class TestGetDueCount:
    """Verifica el conteo de palabras pendientes de repaso."""

    def test_zero_when_empty(self, db: DatabaseManager) -> None:
        """BD vacía: conteo = 0."""
        assert db.get_due_count() == 0

    def test_counts_null_and_overdue(self, db: DatabaseManager) -> None:
        """Cuenta palabras con next_review=NULL y las vencidas."""
        db.add_word("one", "First")         # NULL → pendiente.
        db.add_word("two", "Second")        # NULL → pendiente.
        db.add_word("three", "Third")
        past = (datetime.now() - timedelta(days=1)).isoformat()
        db.update_srs_data("three", 2.5, 1, 1, past)  # Vencida → pendiente.
        assert db.get_due_count() == 3

    def test_excludes_future(self, db: DatabaseManager) -> None:
        """Palabras con next_review en el futuro no se cuentan."""
        db.add_word("soon", "Later")
        future = (datetime.now() + timedelta(days=10)).isoformat()
        db.update_srs_data("soon", 2.5, 6, 2, future)
        assert db.get_due_count() == 0


class TestSearchWordsByPrefix:
    """Verifica la búsqueda de palabras por prefijo (autocompletado)."""

    def test_search_words_by_prefix_empty_db(self, db: DatabaseManager) -> None:
        """BD vacía debe devolver lista vacía."""
        assert db.search_words_by_prefix("hel") == []

    def test_search_words_by_prefix_matches(self, db: DatabaseManager) -> None:
        """Buscar 'hel' con 'hello' y 'help' guardadas devuelve ambas."""
        db.add_word("hello", "A greeting")
        db.add_word("help", "To assist")
        db.add_word("world", "The earth")
        result = db.search_words_by_prefix("hel")
        assert result == ["hello", "help"]

    def test_search_words_by_prefix_no_match(self, db: DatabaseManager) -> None:
        """Buscar un prefijo sin coincidencias devuelve lista vacía."""
        db.add_word("hello", "A greeting")
        assert db.search_words_by_prefix("xyz") == []

    def test_search_words_by_prefix_limit(self, db: DatabaseManager) -> None:
        """El parámetro limit restringe el número de resultados."""
        # Insertar 5 palabras que empiezan por "t".
        for w in ["table", "take", "talk", "tape", "task"]:
            db.add_word(w, f"Definition of {w}")
        result = db.search_words_by_prefix("ta", limit=3)
        assert len(result) == 3
        # Verificar que están ordenadas alfabéticamente.
        assert result == sorted(result)
