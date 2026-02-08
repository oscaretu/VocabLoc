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
