"""Módulo de integración entre GUI y Controlador.

Este módulo es el "pegamento" que conecta la interfaz gráfica (gui.py)
con la lógica de negocio (controller.py). Define los callbacks (funciones
que se ejecutan cuando el usuario interactúa con la GUI) y traduce los
resultados del controlador al formato que espera la ventana.

Flujo de datos:
  Usuario escribe/pega palabra -> GUI llama on_lookup -> App._handle_lookup
    -> Controller.lookup() -> resultado -> GUI.display_result()

  Usuario pulsa Save -> GUI llama on_save -> App._handle_save
    -> Controller.save_word() -> GUI.show_feedback("Saved!")
"""

# webbrowser: módulo estándar de Python para abrir URLs en el navegador del usuario.
import webbrowser
from pathlib import Path
from typing import Optional

from src.controller import Controller, WordStatus
from src.database import DatabaseManager
from src.dictionary_api import lookup_spanish, lookup_word
from src.gui import VocabLocWindow
from src.links import all_links


class App:
    """Aplicación principal que integra GUI y lógica de negocio.

    Crea la base de datos, el controlador y la ventana gráfica,
    y conecta los eventos de la GUI con las acciones del controlador.

    Args:
        db_path: Ruta opcional a la base de datos (para testing).
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        # Crear e inicializar la base de datos.
        self._db = DatabaseManager(db_path=db_path)
        self._db.init_db()  # Crea la tabla si no existe.
        # Crear el controlador que coordina la lógica de búsqueda/guardado.
        self._controller = Controller(self._db)
        self._window: Optional[VocabLocWindow] = None
        # Indica si el quiz está en modo forzado (ignorar fechas de SM-2).
        # Se activa al pulsar "Quiz Again" y se mantiene durante toda la sesión
        # de quiz forzado, hasta que el usuario inicie un quiz normal o salga.
        self._quiz_force_mode: bool = False

    def run(self) -> None:
        """Crea la ventana gráfica y arranca la aplicación.

        Los callbacks (on_lookup, on_save, on_open_link) son métodos de esta
        misma clase. Se los pasamos a la ventana para que los llame cuando
        el usuario interactúe con ella.
        """
        self._window = VocabLocWindow(
            on_lookup=self._handle_lookup,       # Se llama al buscar una palabra.
            on_save=self._handle_save,           # Se llama al pulsar Save.
            on_delete=self._handle_delete,       # Se llama al pulsar Delete.
            on_search_en=self._handle_search_en, # Se llama al pulsar buscar EN.
            on_search_es=self._handle_search_es, # Se llama al pulsar buscar ES.
            on_open_link=self._handle_link,      # Se llama al pulsar un enlace externo.
            on_quiz_start=self._handle_quiz_start,        # Se llama al pulsar Quiz.
            on_quiz_rate=self._handle_quiz_rate,          # Se llama al calificar una tarjeta.
            on_quiz_force_start=self._handle_quiz_force,  # Se llama al pulsar Quiz Again.
            on_autocomplete=self._handle_autocomplete,    # Se llama al escribir (autocompletado).
        )
        # run() inicia el mainloop de tkinter (bucle infinito que escucha eventos).
        self._window.run()

    def close(self) -> None:
        """Cierra la conexión a la base de datos.

        Se llama al cerrar la aplicación (desde main.py) para liberar recursos.
        Es seguro llamarlo varias veces.
        """
        self._db.close()

    def _handle_lookup(self, text: str) -> None:
        """Callback de búsqueda: se ejecuta cuando el usuario busca una palabra.

        Pide al controlador que busque la palabra y muestra el resultado
        en la ventana según el estado (EXISTING, NEW o NOT_FOUND).

        Args:
            text: Palabra escrita o pegada por el usuario.
        """
        if not self._window:
            return

        # El controlador busca en la BD local y en las APIs externas.
        result = self._controller.lookup(text)
        # Generar los enlaces externos (Linguee, Cambridge, Merriam-Webster).
        links = all_links(result.word) if result.word else {}

        if result.status == WordStatus.EXISTING:
            # La palabra ya está en la base de datos local.
            # Mostramos la definición guardada y el contador de repasos.
            # is_existing=True deshabilita el botón Save (ya está guardada).
            self._window.display_result(
                word=result.word,
                definition=result.definition,
                definition_es=result.definition_es,
                context=result.context_sentence,
                status_text=f"Reviewed {result.review_count} times",
                links=links,
                is_existing=True,
                date_added=result.date_added,
                date_modified=result.date_modified,
            )
        elif result.status == WordStatus.NEW:
            # La palabra se encontró en las APIs pero no está guardada.
            # Mostramos la definición y habilitamos Save para que el usuario
            # pueda guardarla si quiere.
            phonetic_text = result.phonetic
            if result.part_of_speech:
                # Combinar fonética y categoría gramatical: "/həˈloʊ/  (noun)"
                phonetic_text = f"{result.phonetic}  ({result.part_of_speech})"
            self._window.display_result(
                word=result.word,
                definition=result.definition,
                definition_es=result.definition_es,
                phonetic=phonetic_text,
                links=links,
                is_existing=False,
            )
        else:
            # No se encontró en ningún sitio.
            self._window.display_result(
                word=result.word or text.strip(),
                definition="No definition found.",
                status_text="Not found",
                links=links,
                is_existing=False,
            )

    def _handle_save(self, word: str, definition: str, definition_es: str, context: str) -> None:
        """Callback de guardado: se ejecuta cuando el usuario pulsa "Save".

        Recoge los datos de la GUI (posiblemente editados por el usuario)
        y los guarda en la base de datos a través del controlador.

        Args:
            word: Palabra a guardar.
            definition: Definición en inglés (editable por el usuario).
            definition_es: Definición en español (editable por el usuario).
            context: Frase de contexto (editable por el usuario).
        """
        success = self._controller.save_word(word, definition, context,
                                             definition_es=definition_es)
        # Mostrar feedback visual al usuario.
        if self._window:
            if success:
                self._window.show_feedback("Saved!")
            else:
                # La palabra ya existe — intentar actualizar sus campos.
                updated = self._controller.update_word(
                    word, definition, context, definition_es=definition_es,
                )
                if updated:
                    self._window.show_feedback("Updated!")
                else:
                    self._window.show_feedback("Error saving.", color="#ff6b6b")

    def _handle_delete(self, word: str) -> None:
        """Callback de eliminación: se ejecuta cuando el usuario confirma "Delete".

        Elimina la palabra de la base de datos y limpia la interfaz.

        Args:
            word: Palabra a eliminar.
        """
        success = self._controller.delete_word(word)
        if self._window:
            if success:
                self._window.show_feedback("Deleted!", color="#ff9800")
                # Limpiar los campos para que no queden datos de la palabra eliminada.
                self._window.display_result(word="")
            else:
                self._window.show_feedback("Not found.", color="#ff6b6b")

    def _handle_search_en(self, word: str) -> str:
        """Callback de búsqueda de definición en inglés.

        Consulta las APIs externas de inglés (Wiktionary, Free Dictionary)
        y devuelve la definición encontrada.

        Args:
            word: La palabra a buscar.

        Returns:
            Definición en inglés, o cadena vacía si no se encontró.
        """
        result = lookup_word(word)
        if result:
            return result["definition"]
        return ""

    def _handle_search_es(self, word: str, definition_en: str) -> str:
        """Callback de búsqueda de definición en español.

        Consulta Wiktionary ES y, si falla, traduce la definición inglesa
        con MyMemory.

        Args:
            word: La palabra a buscar.
            definition_en: Definición en inglés actual (para traducción como fallback).

        Returns:
            Definición en español, o cadena vacía si no se encontró.
        """
        return lookup_spanish(word, definition_en)

    def _handle_link(self, name: str, url: str) -> None:
        """Callback para abrir un enlace externo en el navegador del usuario.

        Se ejecuta cuando el usuario pulsa uno de los enlaces (Linguee,
        Cambridge, Merriam-Webster) en la interfaz.

        Args:
            name: Nombre del diccionario (para logging, no se usa aquí).
            url: URL a abrir.
        """
        # webbrowser.open() abre la URL en el navegador predeterminado del sistema.
        webbrowser.open(url)

    def _handle_autocomplete(self, prefix: str) -> list[str]:
        """Callback de autocompletado: busca palabras guardadas por prefijo.

        Accede directamente a la BD (sin pasar por el controller) porque es
        una consulta trivial de UI que no necesita lógica de negocio.

        Args:
            prefix: Texto escrito por el usuario hasta el momento.

        Returns:
            Lista de palabras que empiezan por el prefijo.
        """
        return self._db.search_words_by_prefix(prefix)

    def _handle_quiz_start(self) -> None:
        """Callback del botón Quiz: carga la primera tarjeta o muestra 'vacío'.

        Pide al controlador la siguiente tarjeta pendiente de repaso.
        Si hay tarjetas, entra en modo quiz. Si no, muestra un mensaje
        con la fecha del próximo repaso y un botón para forzar el quiz.
        """
        if not self._window:
            return
        # Un quiz normal siempre desactiva el modo forzado.
        self._quiz_force_mode = False
        card = self._controller.get_quiz_card()
        if card:
            self._window.enter_quiz_mode(
                word=card.word,
                definition=card.definition,
                definition_es=card.definition_es,
                context=card.context_sentence,
                due_count=card.due_count,
            )
        else:
            next_date = self._controller.get_earliest_review_date() or ""
            self._window.enter_quiz_mode(word="", definition="", definition_es="",
                                         context="", due_count=0)
            self._window.show_quiz_empty(next_review_date=next_date)

    def _handle_quiz_rate(self, word: str, quality: int) -> None:
        """Callback de calificación: registra el resultado y carga la siguiente tarjeta.

        Args:
            word: La palabra calificada.
            quality: Calificación del usuario (1=Again, 3=Hard, 4=Good, 5=Easy).
        """
        if not self._window:
            return
        self._controller.rate_quiz_card(word, quality)
        # Cargar la siguiente tarjeta. Si estamos en modo forzado, ignorar fechas.
        if self._quiz_force_mode:
            card = self._controller.get_quiz_card_any()
        else:
            card = self._controller.get_quiz_card()
        if card:
            self._window.enter_quiz_mode(
                word=card.word,
                definition=card.definition,
                definition_es=card.definition_es,
                context=card.context_sentence,
                due_count=card.due_count,
            )
        else:
            next_date = self._controller.get_earliest_review_date() or ""
            self._window.show_quiz_empty(next_review_date=next_date)

    def _handle_quiz_force(self) -> None:
        """Callback de 'Quiz Again': repasa todas las palabras ignorando fechas.

        Activa el modo forzado para toda la sesión de quiz: las siguientes
        tarjetas también se cargarán ignorando las fechas de SM-2, sin
        necesidad de pulsar 'Quiz Again' tras cada calificación.
        """
        if not self._window:
            return
        self._quiz_force_mode = True
        card = self._controller.get_quiz_card_any()
        if card:
            self._window.enter_quiz_mode(
                word=card.word,
                definition=card.definition,
                definition_es=card.definition_es,
                context=card.context_sentence,
                due_count=card.due_count,
            )
        else:
            self._window.show_quiz_empty()
