"""Algoritmo SM-2 de repetición espaciada para VocabLoc.

SM-2 (SuperMemo 2) es un algoritmo clásico para decidir cuándo repasar
una tarjeta de memoria. La idea central: las tarjetas fáciles se repasan
cada vez menos, y las difíciles se repasan más a menudo.

Cada tarjeta tiene tres valores que el algoritmo actualiza:
- ease_factor (EF): factor de facilidad (mínimo 1.3, empieza en 2.5).
  Cuanto más alto, más fácil considera la tarjeta y más se espacian los repasos.
- interval: días hasta el próximo repaso.
- repetitions: cuántas veces seguidas se ha acertado. Un fallo lo resetea a 0.

El usuario califica cada repaso con un "quality" de 1 a 5:
- 1 (Again): no la recordaba → resetear repeticiones, repasar mañana.
- 3 (Hard): costó recordarla → avanzar pero bajar el EF.
- 4 (Good): la recordaba bien → avanzar normalmente.
- 5 (Easy): fue muy fácil → avanzar y subir el EF.

Referencia: https://en.wikipedia.org/wiki/SuperMemo#SM-2_algorithm
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

# --- Constantes de calificación ---
# Son los valores "quality" que el usuario puede dar a una tarjeta.
# Usar constantes con nombre hace el código más legible que números sueltos.
RATING_AGAIN: int = 1  # No la recordaba en absoluto.
RATING_HARD: int = 3   # Costó recordarla, pero la sabía.
RATING_GOOD: int = 4   # La recordaba bien.
RATING_EASY: int = 5   # Fue muy fácil, la sabía al instante.

# Factor de facilidad mínimo. SM-2 no permite que baje de 1.3
# para evitar repasos excesivamente frecuentes.
_MIN_EASE_FACTOR: float = 1.3


@dataclass
class SRSResult:
    """Resultado del cálculo SM-2 para una tarjeta.

    Contiene los nuevos valores que se guardarán en la base de datos
    tras calificar un repaso.

    Attributes:
        ease_factor: Nuevo factor de facilidad (>= 1.3).
        interval: Días hasta el próximo repaso.
        repetitions: Número de aciertos consecutivos.
        next_review: Fecha/hora del próximo repaso en formato ISO 8601.
    """

    ease_factor: float
    interval: int
    repetitions: int
    next_review: str


def calculate_sm2(
    quality: int,
    ease_factor: float = 2.5,
    interval: int = 0,
    repetitions: int = 0,
) -> SRSResult:
    """Calcula los nuevos parámetros SRS usando el algoritmo SM-2.

    Recibe la calificación del usuario y los valores actuales de la tarjeta,
    y devuelve los nuevos valores actualizados.

    Args:
        quality: Calificación del usuario (1-5). Valores < 3 = fallo.
        ease_factor: Factor de facilidad actual (por defecto 2.5 para tarjetas nuevas).
        interval: Intervalo actual en días (0 = primera vez).
        repetitions: Aciertos consecutivos actuales (0 = nunca acertada o recién fallada).

    Returns:
        SRSResult con los nuevos valores calculados.
    """
    # --- Paso 1: Determinar nuevo intervalo y repeticiones ---
    if quality < 3:
        # Fallo: la tarjeta se resetea. Vuelve a empezar como si fuera nueva.
        # Se repasará mañana (interval=1).
        new_reps = 0
        new_interval = 1
    else:
        # Éxito: avanzar en la secuencia de intervalos.
        if repetitions == 0:
            # Primer acierto: repasar mañana.
            new_interval = 1
        elif repetitions == 1:
            # Segundo acierto consecutivo: repasar en 6 días.
            new_interval = 6
        else:
            # Tercer acierto en adelante: multiplicar el intervalo anterior
            # por el factor de facilidad. round() redondea al entero más cercano.
            new_interval = round(interval * ease_factor)
        new_reps = repetitions + 1

    # --- Paso 2: Actualizar el factor de facilidad (EF) ---
    # Fórmula SM-2: EF' = EF + (0.1 - (5-q) * (0.08 + (5-q) * 0.02))
    # donde q = quality. Si q=5 (fácil), EF sube. Si q<4, EF baja.
    # Se aplica SIEMPRE, tanto en aciertos como en fallos.
    q = quality
    new_ef = ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    # El EF nunca puede bajar de 1.3 (protección del algoritmo).
    new_ef = max(new_ef, _MIN_EASE_FACTOR)

    # --- Paso 3: Calcular la fecha del próximo repaso ---
    # timedelta(days=N) representa una duración de N días.
    # Sumamos esa duración a la fecha/hora actual.
    next_review = (datetime.now() + timedelta(days=new_interval)).isoformat()

    return SRSResult(
        ease_factor=new_ef,
        interval=new_interval,
        repetitions=new_reps,
        next_review=next_review,
    )
