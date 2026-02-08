"""Tests para el algoritmo SM-2 de repetición espaciada.

Verifica que calculate_sm2() produce los intervalos, factores de facilidad
y contadores de repetición correctos según la calificación del usuario.

Se ejecutan con: python -m pytest tests/test_srs.py -v
"""

from datetime import datetime

from src.srs import (
    RATING_AGAIN,
    RATING_EASY,
    RATING_GOOD,
    RATING_HARD,
    calculate_sm2,
)


class TestFirstReview:
    """Verifica el comportamiento en la primera revisión (reps=0, interval=0)."""

    def test_first_review_good(self) -> None:
        """quality=4 (Good) en primera revisión: interval=1, reps=1."""
        result = calculate_sm2(RATING_GOOD, ease_factor=2.5, interval=0, repetitions=0)
        assert result.interval == 1
        assert result.repetitions == 1

    def test_first_review_easy(self) -> None:
        """quality=5 (Easy) en primera revisión: interval=1, reps=1."""
        result = calculate_sm2(RATING_EASY, ease_factor=2.5, interval=0, repetitions=0)
        assert result.interval == 1
        assert result.repetitions == 1


class TestSecondReview:
    """Verifica el segundo acierto consecutivo (reps=1)."""

    def test_second_review_good(self) -> None:
        """quality=4 (Good) con reps=1: interval=6, reps=2."""
        result = calculate_sm2(RATING_GOOD, ease_factor=2.5, interval=1, repetitions=1)
        assert result.interval == 6
        assert result.repetitions == 2


class TestThirdReview:
    """Verifica el tercer acierto y más allá (reps >= 2)."""

    def test_third_review_multiplies(self) -> None:
        """quality=4 con reps=2, interval=6, ef=2.5: interval=round(6*2.5)=15."""
        result = calculate_sm2(RATING_GOOD, ease_factor=2.5, interval=6, repetitions=2)
        assert result.interval == 15
        assert result.repetitions == 3


class TestAgainResets:
    """Verifica que 'Again' (quality < 3) resetea las repeticiones."""

    def test_again_resets(self) -> None:
        """quality=1 (Again): reps=0, interval=1 (repasar mañana)."""
        result = calculate_sm2(RATING_AGAIN, ease_factor=2.5, interval=15, repetitions=5)
        assert result.repetitions == 0
        assert result.interval == 1


class TestEaseFactorChanges:
    """Verifica que el factor de facilidad sube o baja según la calificación."""

    def test_ef_decreases_on_hard(self) -> None:
        """quality=3 (Hard): el EF debe bajar respecto al valor inicial 2.5."""
        result = calculate_sm2(RATING_HARD, ease_factor=2.5, interval=1, repetitions=1)
        assert result.ease_factor < 2.5

    def test_ef_increases_on_easy(self) -> None:
        """quality=5 (Easy): el EF debe subir respecto al valor inicial 2.5."""
        result = calculate_sm2(RATING_EASY, ease_factor=2.5, interval=1, repetitions=1)
        assert result.ease_factor > 2.5

    def test_ef_never_below_minimum(self) -> None:
        """Incluso con muchos fallos consecutivos, el EF nunca baja de 1.3."""
        ef = 2.5
        interval = 0
        reps = 0
        # Simular 20 fallos consecutivos.
        for _ in range(20):
            result = calculate_sm2(RATING_AGAIN, ease_factor=ef, interval=interval,
                                   repetitions=reps)
            ef = result.ease_factor
            interval = result.interval
            reps = result.repetitions
        assert ef >= 1.3


class TestNextReview:
    """Verifica que next_review es una fecha futura válida en ISO 8601."""

    def test_next_review_is_future_date(self) -> None:
        """next_review debe ser posterior a la fecha actual."""
        now = datetime.now()
        result = calculate_sm2(RATING_GOOD, ease_factor=2.5, interval=0, repetitions=0)
        # Parsear la fecha ISO generada por el algoritmo.
        next_dt = datetime.fromisoformat(result.next_review)
        assert next_dt > now
