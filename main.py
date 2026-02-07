"""Punto de entrada de VocabLoc.

Este es el archivo que se ejecuta para arrancar la aplicación:
  python main.py          # Modo normal (solo errores en consola)
  python main.py --log    # Modo detallado (muestra SQL, llamadas API, etc.)

La búsqueda se activa de dos formas:
  1. Escribir una palabra en el campo de texto y pulsar Enter.
  2. Copiar una palabra al portapapeles desde cualquier programa.
"""

# argparse: para procesar argumentos de línea de comandos (--log).
import argparse
# logging: sistema de mensajes de depuración de Python.
# Permite imprimir mensajes con distintos niveles de importancia:
# DEBUG (detalle máximo) < INFO < WARNING < ERROR < CRITICAL
import logging

from src.app import App


def main() -> None:
    """Inicia la aplicación VocabLoc.

    Configura el sistema de logging según los argumentos de la terminal,
    crea la aplicación y la ejecuta. Al cerrar (o pulsar Ctrl+C),
    cierra limpiamente la conexión a la base de datos.
    """
    # Configurar los argumentos de línea de comandos.
    parser = argparse.ArgumentParser(description="VocabLoc - Personal Vocabulary Assistant")
    parser.add_argument(
        "--log", action="store_true",
        # action="store_true": si el usuario pone --log, args.log será True.
        # Si no lo pone, será False. No necesita un valor adicional.
        help="Enable detailed logging to console (SQL queries, API calls, etc.)",
    )
    args = parser.parse_args()

    # Si --log está activado, mostrar TODOS los mensajes (DEBUG = máximo detalle).
    # Si no, solo mostrar WARNING y superiores (errores importantes).
    level = logging.DEBUG if args.log else logging.WARNING
    # basicConfig() configura el formato y nivel de los mensajes de log.
    logging.basicConfig(
        level=level,
        # Formato: "14:30:05 [DEBUG] src.database: SQL: SELECT * ..."
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",  # Solo hora, sin fecha.
    )

    # Crear la aplicación y ejecutarla.
    app = App()
    try:
        # app.run() abre la ventana y se queda en el mainloop de tkinter
        # hasta que el usuario la cierra.
        app.run()
    except KeyboardInterrupt:
        # KeyboardInterrupt ocurre cuando el usuario pulsa Ctrl+C en la terminal.
        logging.getLogger(__name__).info("Interrupted by user (Ctrl+C)")
    finally:
        # 'finally' se ejecuta SIEMPRE, tanto si el programa terminó bien
        # como si hubo un error. Aquí cerramos la base de datos limpiamente.
        app.close()


# Convención Python: solo ejecutar main() si este archivo se ejecuta directamente
# (python main.py), no si se importa como módulo desde otro archivo.
if __name__ == "__main__":
    main()
