"""Script de exportación de la base de datos de VocabLoc.

Permite exportar todas las palabras guardadas a formato JSON o CSV,
útil para importar en Anki u otras herramientas de estudio.

Uso desde la terminal:
  python export.py                       # Exportar a JSON (por defecto)
  python export.py --format csv          # Exportar a CSV
  python export.py --format csv -o mi_archivo.csv  # CSV con nombre personalizado
"""

# argparse: módulo estándar para procesar argumentos de línea de comandos
# (los --format, --output que el usuario escribe tras "python export.py").
import argparse
# csv: módulo estándar para leer/escribir archivos CSV (valores separados por comas).
# CSV es un formato de texto simple que se puede abrir con Excel o Google Sheets.
import csv
# json: módulo estándar para leer/escribir archivos JSON.
# JSON es un formato de texto muy usado para intercambiar datos entre programas.
import json
import sys
from pathlib import Path

from src.database import DatabaseManager
from src.config import DB_PATH


def export_json(words: list[dict], output_path: Path) -> None:
    """Exporta las palabras a un archivo JSON.

    JSON guarda los datos con su estructura completa (listas, diccionarios).
    Ejemplo de salida:
      [
        {"word": "hello", "definition": "A greeting", "definition_es": "Un saludo", ...},
        {"word": "world", "definition": "The earth", ...}
      ]

    Args:
        words: Lista de diccionarios con datos de palabras.
        output_path: Ruta del archivo de salida.
    """
    # 'with open(...) as f:' abre el archivo y lo cierra automáticamente al salir
    # del bloque 'with', incluso si ocurre un error.
    # encoding="utf-8" permite caracteres especiales (acentos, ñ, etc.).
    with open(output_path, "w", encoding="utf-8") as f:
        # json.dump() convierte la lista de Python a texto JSON y lo escribe en el archivo.
        # indent=2: formato bonito con 2 espacios de indentación.
        # ensure_ascii=False: permite escribir caracteres como ñ, á directamente
        # (en vez de convertirlos a códigos como \u00f1).
        json.dump(words, f, indent=2, ensure_ascii=False)
    print(f"Exported {len(words)} words to {output_path}")


def export_csv(words: list[dict], output_path: Path) -> None:
    """Exporta las palabras a un archivo CSV.

    CSV es un formato tabular (como una tabla de Excel): la primera fila
    tiene los nombres de las columnas, y cada fila siguiente es una palabra.
    Se puede abrir directamente con Excel, LibreOffice Calc, o importar en Anki.

    Args:
        words: Lista de diccionarios con datos de palabras.
        output_path: Ruta del archivo de salida.
    """
    if not words:
        print("No words to export.")
        return

    # Columnas que se incluirán en el CSV (en este orden).
    fieldnames = ["word", "definition", "definition_es", "context_sentence",
                  "source_url", "date_added", "date_modified", "review_count",
                  "ease_factor", "srs_interval", "srs_repetitions", "next_review"]
    # newline="" evita líneas en blanco extra en Windows.
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        # DictWriter escribe diccionarios como filas CSV.
        # extrasaction="ignore": si un diccionario tiene claves extra (como "id"),
        # las ignora en vez de dar error.
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()   # Escribe la primera fila con los nombres de columnas.
        writer.writerows(words)  # Escribe cada palabra como una fila.
    print(f"Exported {len(words)} words to {output_path}")


def main() -> None:
    """Punto de entrada del script de exportación.

    Procesa los argumentos de la terminal y ejecuta la exportación.
    """
    # ArgumentParser crea una interfaz de línea de comandos con ayuda automática.
    # Si el usuario ejecuta "python export.py --help", muestra las opciones.
    parser = argparse.ArgumentParser(description="Export VocabLoc database")
    parser.add_argument(
        "--format", choices=["json", "csv"], default="json",
        help="Output format (default: json)",
    )
    parser.add_argument(
        "--output", "-o", type=str, default=None,
        help="Output file path (default: vocabloc_export.<format>)",
    )
    # parse_args() lee los argumentos que el usuario escribió en la terminal.
    args = parser.parse_args()

    # Si no se especificó archivo de salida, usar un nombre por defecto.
    output_path = Path(args.output) if args.output else Path(f"vocabloc_export.{args.format}")

    # Verificar que la base de datos existe antes de intentar exportar.
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH}")
        sys.exit(1)  # sys.exit(1) termina el programa con código de error.

    # Abrir la base de datos, leer todas las palabras y cerrar.
    db = DatabaseManager()
    db.init_db()
    words = db.get_all_words()
    db.close()

    if not words:
        print("No words in database.")
        return

    # Exportar según el formato elegido.
    if args.format == "json":
        export_json(words, output_path)
    else:
        export_csv(words, output_path)


# Esta línea es una convención de Python: solo ejecuta main() si este archivo
# se ejecuta directamente (python export.py), no si se importa desde otro archivo.
if __name__ == "__main__":
    main()
