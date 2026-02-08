"""Interfaz gráfica de VocabLoc con tkinter.

Ventana persistente con barra de entrada para buscar palabras.
Muestra definición (inglés y español) con preview Markdown, contexto,
enlaces externos y permite guardar.
Monitoriza el portapapeles para detectar nuevas palabras.

tkinter es la librería gráfica incluida con Python. No necesita instalación
adicional. Permite crear ventanas, botones, campos de texto, etc.

Conceptos clave de tkinter:
- Widget: cada elemento visual (botón, campo de texto, etiqueta...).
- Grid: sistema de filas/columnas para posicionar widgets (como una tabla).
- Mainloop: bucle infinito que mantiene la ventana abierta y escucha
  eventos (clics, teclas, etc.) hasta que el usuario la cierra.
"""

import re
import tkinter as tk               # 'tk' es el alias estándar para tkinter.
from datetime import datetime       # Para convertir fechas ISO a formato español.
from tkinter import font as tkfont  # Sub-módulo para gestionar fuentes tipográficas.
from tkinter import messagebox      # Sub-módulo para diálogos emergentes (confirmar, avisar, etc.).
# Callable[[str, str], None] significa "una función que recibe dos strings y
# no devuelve nada". Se usa para definir el tipo de los callbacks (funciones
# que se llaman cuando ocurre un evento, como pulsar un botón).
from typing import Callable, Optional

from src.config import WINDOW_HEIGHT, WINDOW_TOPMOST, WINDOW_WIDTH

# Cada cuántos milisegundos se comprueba si el portapapeles ha cambiado.
# 800ms = 0.8 segundos. Un valor más bajo detecta antes pero consume más CPU.
_CLIPBOARD_POLL_MS: int = 800


# ============================================================================
# FUNCIONES AUXILIARES PARA RENDERIZAR MARKDOWN
# ============================================================================

def _render_markdown(text_widget: tk.Text, raw: str) -> None:
    """Renderiza Markdown básico en un widget Text usando tags.

    Convierte texto Markdown (el formato con ** para negrita, * para cursiva,
    # para títulos, etc.) en texto con formato visual dentro de un widget
    de tkinter. Cada estilo se aplica mediante "tags" (etiquetas internas
    de tkinter que asocian estilos a trozos de texto).

    Soporta: **bold**, *italic*, `code`, # headers, - listas, > blockquote.

    Args:
        text_widget: Widget Text de destino (se limpia antes de insertar).
        raw: Texto Markdown sin procesar.
    """
    # Borrar todo el contenido previo del widget.
    # "1.0" = línea 1, carácter 0 (el inicio). tk.END = el final del texto.
    text_widget.delete("1.0", tk.END)

    lines = raw.split("\n")
    # enumerate() devuelve pares (índice, elemento): (0, "primera línea"), (1, "segunda"), ...
    for i, line in enumerate(lines):
        # Añadir salto de línea entre líneas (excepto antes de la primera).
        if i > 0:
            text_widget.insert(tk.END, "\n")

        # Detectar encabezados: líneas que empiezan con # (h1), ## (h2), ### (h3).
        header_match = re.match(r"^(#{1,3})\s+(.+)$", line)
        if header_match:
            level = len(header_match.group(1))  # Número de # = nivel del título.
            tag = f"h{level}"                   # "h1", "h2" o "h3".
            text_widget.insert(tk.END, header_match.group(2), tag)
            continue  # 'continue' salta al siguiente ciclo del for (siguiente línea).

        # Detectar citas: líneas que empiezan con "> ".
        if line.startswith("> "):
            text_widget.insert(tk.END, line[2:], "blockquote")
            continue

        # Detectar listas: líneas que empiezan con "- " o "* ".
        list_match = re.match(r"^(\s*)[-*]\s+(.+)$", line)
        if list_match:
            indent = "  " if list_match.group(1) else ""
            # \u2022 es el carácter Unicode del punto de viñeta (bullet): "•"
            text_widget.insert(tk.END, f"{indent}\u2022 ", "list_bullet")
            _insert_inline(text_widget, list_match.group(2))
            continue

        # Línea normal: aplicar solo formato inline (negrita, cursiva, código).
        _insert_inline(text_widget, line)


def _insert_inline(text_widget: tk.Text, text: str) -> None:
    """Inserta texto con formato inline (bold, italic, code) en el widget.

    Busca patrones de Markdown dentro de una línea y los inserta con el
    tag (estilo visual) correspondiente. El texto que no coincide con
    ningún patrón se inserta como texto normal sin formato.

    Args:
        text_widget: Widget Text destino.
        text: Texto con posible formato inline Markdown.
    """
    # re.compile() compila un patrón regex (expresión regular) para reutilizarlo.
    # El '|' separa alternativas: busca código, O negrita, O cursiva.
    # El orden importa: primero los más específicos (**bold**) antes que (*italic*).
    pattern = re.compile(
        r"(`[^`]+`)"           # `code`     -- texto entre backticks
        r"|(\*\*[^*]+\*\*)"   # **bold**   -- texto entre doble asterisco
        r"|(__[^_]+__)"        # __bold__   -- texto entre doble guion bajo
        r"|(\*[^*]+\*)"       # *italic*   -- texto entre un solo asterisco
        r"|(_[^_]+_)"         # _italic_   -- texto entre un solo guion bajo
    )

    last_end = 0  # Posición donde terminó la última coincidencia.
    # finditer() encuentra todas las coincidencias del patrón en el texto.
    for match in pattern.finditer(text):
        # Insertar el texto normal que hay ANTES de esta coincidencia.
        if match.start() > last_end:
            text_widget.insert(tk.END, text[last_end:match.start()])

        matched = match.group()
        # Según el tipo de formato, insertar con el tag correspondiente.
        # matched[1:-1] quita el primer y último carácter (los delimitadores).
        # matched[2:-2] quita los dos primeros y dos últimos.
        if matched.startswith("`"):
            text_widget.insert(tk.END, matched[1:-1], "code")
        elif matched.startswith("**") or matched.startswith("__"):
            text_widget.insert(tk.END, matched[2:-2], "bold")
        elif matched.startswith("*") or matched.startswith("_"):
            text_widget.insert(tk.END, matched[1:-1], "italic")

        last_end = match.end()

    # Insertar el texto normal restante después de la última coincidencia.
    if last_end < len(text):
        text_widget.insert(tk.END, text[last_end:])


class VocabLocWindow:
    """Ventana principal de VocabLoc.

    Esta clase crea y gestiona toda la interfaz gráfica. Usa un patrón
    de "callbacks": en vez de ejecutar directamente la lógica de búsqueda
    o guardado, llama a funciones externas que le pasan al crearla.
    Esto separa la interfaz de la lógica de negocio.

    Args:
        on_lookup: Función que se llama al buscar una palabra. Recibe (word,).
        on_save: Función que se llama al pulsar Guardar. Recibe (word, definition, definition_es, context).
        on_delete: Función que se llama al pulsar Eliminar. Recibe (word,).
        on_search_en: Función que se llama al pulsar buscar definición EN. Recibe (word,) y devuelve str.
        on_search_es: Función que se llama al pulsar buscar definición ES. Recibe (word, definition_en) y devuelve str.
        on_open_link: Función que se llama al pulsar un enlace externo. Recibe (name, url).
        on_autocomplete: Función que se llama al escribir en el campo de búsqueda. Recibe (prefix,) y devuelve list[str].
    """

    def __init__(
        self,
        on_lookup: Optional[Callable[[str], None]] = None,
        on_save: Optional[Callable[[str, str, str, str], None]] = None,
        on_delete: Optional[Callable[[str], None]] = None,
        on_search_en: Optional[Callable[[str], str]] = None,
        on_search_es: Optional[Callable[[str, str], str]] = None,
        on_open_link: Optional[Callable[[str, str], None]] = None,
        on_quiz_start: Optional[Callable[[], None]] = None,
        on_quiz_rate: Optional[Callable[[str, int], None]] = None,
        on_quiz_force_start: Optional[Callable[[], None]] = None,
        on_autocomplete: Optional[Callable[[str], list[str]]] = None,
    ) -> None:
        # Guardar los callbacks como atributos para usarlos luego.
        self._on_lookup = on_lookup
        self._on_save = on_save
        self._on_delete = on_delete
        self._on_search_en = on_search_en
        self._on_search_es = on_search_es
        self._on_open_link = on_open_link
        self._on_quiz_start = on_quiz_start
        self._on_quiz_rate = on_quiz_rate
        self._on_quiz_force_start = on_quiz_force_start
        self._on_autocomplete = on_autocomplete
        # Para detectar cambios en el portapapeles, guardamos el último valor.
        self._last_clipboard: str = ""
        # Control del modo preview (ver definición con formato Markdown).
        self._preview_mode: bool = False
        self._raw_definition: str = ""  # Texto "crudo" antes de renderizar Markdown.
        # Bandera para ignorar eventos <<Modified>> durante actualizaciones
        # programáticas (ej: display_result rellenando los campos).
        self._updating_display: bool = False
        # --- Estado del modo quiz ---
        self._quiz_mode: bool = False
        self._quiz_answer_shown: bool = False
        self._quiz_current_word: str = ""

        # --- Estado del autocomplete ---
        # ID del after() pendiente para debounce (evitar consultas mientras se escribe rápido).
        self._ac_after_id: Optional[str] = None

        # --- Crear la ventana principal ---
        # tk.Tk() crea la ventana raíz de la aplicación.
        self._root = tk.Tk()
        self._root.title("VocabLoc")
        # geometry() establece el tamaño inicial: "450x500" = 450px ancho x 500px alto.
        self._root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        # Tamaño mínimo para que no se pueda encoger demasiado.
        self._root.minsize(350, 300)
        # topmost=True: la ventana siempre queda por encima de las demás.
        self._root.attributes("-topmost", WINDOW_TOPMOST)
        # Fondo oscuro para toda la ventana (color en hexadecimal).
        self._root.configure(bg="#2b2b2b")

        # bind() asocia un evento a una acción. Aquí: al pulsar Escape, cerrar.
        # 'lambda e:' es una función anónima que recibe el evento 'e' (que ignoramos).
        self._root.bind("<Escape>", lambda e: self._root.destroy())

        # Construir todos los widgets (botones, campos de texto, etc.).
        self._build_ui()
        # Diccionario que almacena los enlaces externos {nombre: url}.
        self._links: dict[str, str] = {}
        # Iniciar la monitorización del portapapeles.
        self._poll_clipboard()

    def _build_ui(self) -> None:
        """Construye todos los widgets de la interfaz con grid layout.

        Grid layout organiza los widgets en una tabla de filas y columnas.
        Cada widget se coloca con .grid(row=N, column=0).
        La variable 'row' se incrementa para ir colocando widgets uno debajo de otro.

        Estructura visual de la ventana (de arriba a abajo):
          Fila 0:  [Campo de texto para escribir la palabra] [Botón Lookup]
          Fila 1:  ────────── línea separadora ──────────
          Fila 2:  palabra (azul)    fonética (gris)    estado (gris)
          Fila 3:  "Definición (ES):"
          Fila 4:  [Área de texto con la definición en español]
          Fila 5:  "Definition:"                        [Preview]
          Fila 6:  [Área de texto con la definición en inglés]  <- esta crece
          Fila 7:  "Context:"
          Fila 8:  [Área de texto para frase de contexto]
          Fila 9:  Fechas (Alta / Modificado)
          Fila 10: Linguee   Cambridge   Merriam-Webster  (enlaces)
          Fila 11: Mensaje de feedback ("Saved!", etc.)
          Fila 12: [Save]  [Close]  [Quiz]  ... [Delete]
        """
        # --- Colores del tema oscuro (dark theme) ---
        # Los colores se definen en formato hexadecimal: #RRGGBB
        # donde RR=rojo, GG=verde, BB=azul (00=mínimo, FF=máximo).
        style_fg = "#e0e0e0"   # Gris claro para el texto (foreground).
        style_bg = "#2b2b2b"   # Gris muy oscuro para el fondo (background).
        entry_bg = "#3c3f41"   # Gris medio para campos de texto editables.
        accent = "#4a9eff"     # Azul para botones y elementos destacados.

        # --- Fuentes tipográficas ---
        title_font = tkfont.Font(family="Helvetica", size=14, weight="bold")
        label_font = tkfont.Font(family="Helvetica", size=10)
        small_font = tkfont.Font(family="Helvetica", size=9)

        # Guardar fuentes y colores como atributos de la instancia (self._xxx)
        # para poder usarlos en otros métodos de la clase.
        self._label_font = label_font
        self._small_font = small_font
        self._accent = accent
        self._style_fg = style_fg
        self._style_bg = style_bg
        self._entry_bg = entry_bg

        # --- Frame principal que contiene todo ---
        # Un Frame es un contenedor invisible que agrupa widgets.
        # pack(fill=BOTH, expand=True) hace que ocupe todo el espacio disponible.
        # padx/pady añaden márgenes internos en píxeles.
        main = tk.Frame(self._root, bg=style_bg, padx=15, pady=10)
        main.pack(fill=tk.BOTH, expand=True)
        # columnconfigure(0, weight=1): la columna 0 se expande al redimensionar.
        main.columnconfigure(0, weight=1)
        # rowconfigure(6, weight=1): solo la fila 6 (definición EN) crece al
        # hacer la ventana más grande. Las demás filas mantienen su tamaño fijo.
        main.rowconfigure(6, weight=1)

        # Contador de filas: se incrementa tras colocar cada widget.
        row = 0

        # --- Fila 0: Barra de entrada (campo de texto + botón Lookup) ---
        input_frame = tk.Frame(main, bg=style_bg)
        # sticky="ew" = expandir en dirección East-West (horizontal).
        input_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        input_frame.columnconfigure(0, weight=1)

        # tk.Entry: campo de texto de una sola línea para escribir la palabra.
        self._entry = tk.Entry(
            input_frame, font=title_font, fg=style_fg, bg=entry_bg,
            insertbackground=style_fg,  # Color del cursor de texto.
            relief=tk.FLAT,             # Sin borde 3D (aspecto plano/moderno).
        )
        self._entry.grid(row=0, column=0, sticky="ew", ipady=4)
        # bind("<Return>", ...): al pulsar Enter, ejecutar búsqueda.
        self._entry.bind("<Return>", lambda e: self._trigger_lookup())
        # Si el usuario hace clic en el campo de búsqueda durante el quiz,
        # salir del modo quiz para que pueda ver los resultados.
        self._entry.bind("<Button-1>", lambda e: self._exit_quiz_if_active())
        # --- Bindings para autocompletado ---
        # <KeyRelease>: cada vez que el usuario suelta una tecla, se evalúa
        # si hay que mostrar sugerencias de autocompletado.
        self._entry.bind("<KeyRelease>", self._on_entry_keyrelease)
        # <Down>: si el dropdown está visible, mover foco al listbox.
        self._entry.bind("<Down>", self._on_entry_down)
        # <FocusOut>: al perder el foco, ocultar el dropdown tras un breve
        # retardo (200ms) para que un clic en el listbox se procese primero.
        # El callback comprueba si el foco fue al listbox antes de ocultar.
        self._entry.bind("<FocusOut>", lambda e: self._root.after(200, self._hide_autocomplete_if_unfocused))
        # focus_set(): que el cursor empiece en este campo al abrir la ventana.
        self._entry.focus_set()

        # Botón "Lookup" junto al campo de texto.
        # command=self._trigger_lookup: función a ejecutar al hacer clic.
        tk.Button(
            input_frame, text="Lookup", font=label_font, fg="white", bg=accent,
            activebackground="#3a8eef", relief=tk.FLAT, padx=12, pady=3,
            command=self._trigger_lookup,
        ).grid(row=0, column=1, padx=(8, 0))

        # Checkbox para pausar la monitorización del portapapeles.
        # BooleanVar es una variable especial de tkinter que se puede vincular
        # a un Checkbutton: cuando el usuario marca/desmarca, el valor cambia
        # automáticamente entre True y False.
        self._clipboard_paused = tk.BooleanVar(value=False)
        tk.Checkbutton(
            input_frame, text="Pause clipboard", font=small_font,
            variable=self._clipboard_paused,
            fg=style_fg, bg=style_bg, selectcolor=entry_bg,
            activebackground=style_bg, activeforeground=style_fg,
        ).grid(row=0, column=2, padx=(8, 0))

        row += 1

        # --- Fila 1: Línea separadora horizontal ---
        # Un Frame de 1px de alto con color gris oscuro simula una línea.
        tk.Frame(main, bg="#444444", height=1).grid(
            row=row, column=0, sticky="ew", pady=(0, 8)
        )

        row += 1

        # --- Fila 2: Palabra + Fonética + Estado ---
        # Un Frame horizontal para colocar tres etiquetas en una misma fila.
        self._word_frame = tk.Frame(main, bg=style_bg)
        word_frame = self._word_frame
        word_frame.grid(row=row, column=0, sticky="ew", pady=(0, 5))

        # La palabra buscada (en azul, negrita, alineada a la izquierda).
        self._word_label = tk.Label(
            word_frame, text="", font=title_font, fg=accent, bg=style_bg, anchor="w"
        )
        # pack(side=LEFT) coloca el widget a la izquierda dentro del frame.
        self._word_label.pack(side=tk.LEFT)

        # Fonética (ej: "/həˈloʊ/") en gris claro.
        self._phonetic_label = tk.Label(
            word_frame, text="", font=small_font, fg="#888888", bg=style_bg, anchor="w"
        )
        self._phonetic_label.pack(side=tk.LEFT, padx=(10, 0))

        # Estado (ej: "Reviewed 3 times") alineado a la derecha.
        self._status_label = tk.Label(
            word_frame, text="", font=small_font, fg="#888888", bg=style_bg, anchor="e"
        )
        self._status_label.pack(side=tk.RIGHT)

        row += 1

        # --- Fila 3: Cabecera "Definición (ES):" ---
        self._def_es_header_label = tk.Label(
            main, text="Definición (ES):", font=label_font, fg=style_fg,
            bg=style_bg, anchor="w",
        )
        self._def_es_header_label.grid(row=row, column=0, sticky="ew", pady=(5, 2))

        row += 1

        # --- Fila 4: Definición en español (altura fija: 3 líneas) + botón buscar ---
        self._def_es_frame = tk.Frame(main, bg=style_bg)
        def_es_frame = self._def_es_frame
        def_es_frame.grid(row=row, column=0, sticky="ew")
        def_es_frame.columnconfigure(0, weight=1)

        # height=3 fija la altura a 3 líneas de texto (no se expande al redimensionar).
        self._definition_es_text = tk.Text(
            def_es_frame, height=3, font=label_font, fg=style_fg, bg=entry_bg,
            insertbackground=style_fg, wrap=tk.WORD, relief=tk.FLAT, padx=5, pady=5,
        )
        self._definition_es_text.grid(row=0, column=0, sticky="ew")
        self._definition_es_text.bind("<<Modified>>", self._on_text_modified)

        # Botón para buscar/rebuscar la definición en español.
        tk.Button(
            def_es_frame, text="\U0001f50d", font=small_font,
            fg=style_fg, bg="#3c3f41", activebackground="#555555",
            relief=tk.FLAT, padx=4, pady=2, cursor="hand2",
            command=self._search_definition_es,
        ).grid(row=0, column=1, sticky="n", padx=(4, 0), pady=(0, 0))

        row += 1

        # --- Fila 5: Cabecera "Definition:" + botón Preview ---
        self._def_header = tk.Frame(main, bg=style_bg)
        def_header = self._def_header
        def_header.grid(row=row, column=0, sticky="ew", pady=(8, 2))

        tk.Label(
            def_header, text="Definition:", font=label_font, fg=style_fg,
            bg=style_bg, anchor="w",
        ).pack(side=tk.LEFT)

        # Botón "Preview" para alternar entre edición y vista renderizada.
        # cursor="hand2" muestra la manita al pasar el ratón (indica que es clicable).
        self._preview_btn = tk.Label(
            def_header, text="Preview", font=small_font, fg="#888888",
            bg=style_bg, cursor="hand2",
        )
        self._preview_btn.pack(side=tk.RIGHT)
        # "<Button-1>" = clic izquierdo del ratón.
        self._preview_btn.bind("<Button-1>", lambda e: self._toggle_preview())

        row += 1

        # --- Fila 6: Definición en inglés (área de texto expandible) + botón buscar ---
        # Un Frame horizontal para colocar el campo de texto y el botón lado a lado.
        self._def_en_frame = tk.Frame(main, bg=style_bg)
        def_en_frame = self._def_en_frame
        def_en_frame.grid(row=row, column=0, sticky="nsew")
        def_en_frame.columnconfigure(0, weight=1)  # El texto ocupa todo el ancho.
        def_en_frame.rowconfigure(0, weight=1)      # El texto crece verticalmente.

        # tk.Text: campo de texto multilínea (a diferencia de Entry que es una línea).
        # wrap=WORD: corta las líneas en los espacios entre palabras (no a mitad de palabra).
        self._definition_text = tk.Text(
            def_en_frame, font=label_font, fg=style_fg, bg=entry_bg,
            insertbackground=style_fg, wrap=tk.WORD, relief=tk.FLAT, padx=5, pady=5,
        )
        self._definition_text.grid(row=0, column=0, sticky="nsew")
        # Configurar los estilos visuales para Markdown (negrita, cursiva, etc.).
        self._setup_markdown_tags()
        # <<Modified>>: evento virtual que tkinter lanza cuando el contenido
        # del Text cambia (tanto por teclado como programáticamente).
        self._definition_text.bind("<<Modified>>", self._on_text_modified)

        # Botón para buscar/rebuscar la definición en inglés en las APIs.
        tk.Button(
            def_en_frame, text="\U0001f50d", font=small_font,
            fg=style_fg, bg="#3c3f41", activebackground="#555555",
            relief=tk.FLAT, padx=4, pady=2, cursor="hand2",
            command=self._search_definition_en,
        ).grid(row=0, column=1, sticky="n", padx=(4, 0), pady=(0, 0))

        row += 1

        # --- Fila 7: Cabecera "Context:" ---
        self._context_header_label = tk.Label(
            main, text="Context:", font=label_font, fg=style_fg,
            bg=style_bg, anchor="w",
        )
        self._context_header_label.grid(row=row, column=0, sticky="ew", pady=(8, 2))

        row += 1

        # --- Fila 8: Frase de contexto (altura fija: 2 líneas) ---
        self._context_text = tk.Text(
            main, height=2, font=label_font, fg=style_fg, bg=entry_bg,
            insertbackground=style_fg, wrap=tk.WORD, relief=tk.FLAT, padx=5, pady=5,
        )
        self._context_text.grid(row=row, column=0, sticky="ew")
        self._context_text.bind("<<Modified>>", self._on_text_modified)

        row += 1

        # --- Fila 9: Fechas de alta y última modificación (solo lectura) ---
        self._dates_frame = tk.Frame(main, bg=style_bg)
        dates_frame = self._dates_frame
        dates_frame.grid(row=row, column=0, sticky="ew", pady=(4, 0))

        # Label para la fecha de alta (cuándo se guardó por primera vez).
        self._date_added_label = tk.Label(
            dates_frame, text="", font=small_font, fg="#888888", bg=style_bg,
            anchor="w",
        )
        self._date_added_label.pack(side=tk.LEFT)

        # Label para la fecha de última modificación.
        self._date_modified_label = tk.Label(
            dates_frame, text="", font=small_font, fg="#888888", bg=style_bg,
            anchor="w",
        )
        self._date_modified_label.pack(side=tk.LEFT, padx=(20, 0))

        row += 1

        # Los enlaces (Linguee, Cambridge, etc.) se crean dinámicamente
        # en display_result() cada vez que se busca una palabra.
        self._links_frame = tk.Frame(main, bg=style_bg)
        self._links_frame.grid(row=row, column=0, sticky="ew", pady=(8, 3))

        row += 1

        # --- Mensaje de feedback ---
        # Muestra mensajes temporales como "Saved!", "Already exists.", etc.
        self._feedback_label = tk.Label(
            main, text="Type a word or copy to clipboard...",
            font=small_font, fg="#888888", bg=style_bg,
        )
        self._feedback_label.grid(row=row, column=0, sticky="ew", pady=(2, 5))

        row += 1

        # --- Fila 11: Botones Save y Close ---
        button_frame = tk.Frame(main, bg=style_bg)
        button_frame.grid(row=row, column=0, sticky="ew", pady=(5, 0))

        # Botón "Save": empieza deshabilitado hasta que haya una palabra nueva.
        # state=DISABLED: el botón no se puede pulsar (se activa cuando hay datos).
        # fg="#1a1a2e" (texto oscuro) sobre bg="#5cb85c" (verde) = alto contraste.
        self._save_button = tk.Button(
            button_frame, text="Save", font=label_font,
            fg="#1a1a2e", bg="#5cb85c", activebackground="#4cae4c",
            activeforeground="#1a1a2e",
            relief=tk.FLAT, padx=20, pady=5,
            command=self._handle_save, state=tk.DISABLED,
        )
        self._save_button.pack(side=tk.LEFT, padx=(0, 10))

        # Botón "Close": cierra la ventana (equivalente a pulsar Escape).
        # fg="#e0e0e0" (texto claro) sobre bg="#555555" (gris medio) = legible.
        tk.Button(
            button_frame, text="Close", font=label_font,
            fg="#e0e0e0", bg="#555555", activebackground="#666666",
            activeforeground="#e0e0e0",
            relief=tk.FLAT, padx=20, pady=5,
            command=self._root.destroy,
        ).pack(side=tk.LEFT, padx=(0, 10))

        # Botón "Quiz": inicia el modo de repaso con repetición espaciada.
        # Color amarillo (#f0ad4e) para destacar como acción secundaria.
        # Durante el quiz, cambia a "Exit Quiz" en rojo.
        self._quiz_button = tk.Button(
            button_frame, text="Quiz", font=label_font,
            fg="#1a1a2e", bg="#f0ad4e", activebackground="#eea236",
            activeforeground="#1a1a2e",
            relief=tk.FLAT, padx=20, pady=5,
            command=self._handle_quiz_button,
        )
        self._quiz_button.pack(side=tk.LEFT)

        # Botón "Delete": separado a la derecha para evitar pulsarlo por error.
        # Solo se activa para palabras que ya están en la BD.
        # fg="#1a1a2e" (texto oscuro) sobre bg="#d9534f" (rojo) = alto contraste.
        self._delete_button = tk.Button(
            button_frame, text="Delete", font=label_font,
            fg="#1a1a2e", bg="#d9534f", activebackground="#c9302c",
            activeforeground="#1a1a2e",
            relief=tk.FLAT, padx=20, pady=5,
            command=self._handle_delete, state=tk.DISABLED,
        )
        # pack(side=RIGHT) lo empuja al extremo derecho del frame,
        # separándolo visualmente de Save y Close.
        self._delete_button.pack(side=tk.RIGHT)

        # --- Lista de widgets normales (filas 2-10) ---
        # Se guardan con sus parámetros de grid para poder ocultarlos/mostrarlos
        # al entrar/salir del modo quiz.
        self._normal_widgets: list[tuple[tk.Widget, dict]] = [
            (self._word_frame, {"row": 2, "column": 0, "sticky": "ew", "pady": (0, 5)}),
            (self._def_es_header_label, {"row": 3, "column": 0, "sticky": "ew", "pady": (5, 2)}),
            (self._def_es_frame, {"row": 4, "column": 0, "sticky": "ew"}),
            (self._def_header, {"row": 5, "column": 0, "sticky": "ew", "pady": (8, 2)}),
            (self._def_en_frame, {"row": 6, "column": 0, "sticky": "nsew"}),
            (self._context_header_label, {"row": 7, "column": 0, "sticky": "ew", "pady": (8, 2)}),
            (self._context_text, {"row": 8, "column": 0, "sticky": "ew"}),
            (self._dates_frame, {"row": 9, "column": 0, "sticky": "ew", "pady": (4, 0)}),
            (self._links_frame, {"row": 10, "column": 0, "sticky": "ew", "pady": (8, 3)}),
        ]

        # --- Quiz overlay frame ---
        # Se construye pero NO se coloca con grid. Solo se muestra al entrar
        # en modo quiz. Ocupa el espacio de los widgets normales (filas 2-10).
        self._quiz_frame = tk.Frame(main, bg=style_bg)

        # Palabra grande en azul (la pregunta del quiz).
        self._quiz_word_label = tk.Label(
            self._quiz_frame, text="", font=("Helvetica", 20, "bold"),
            fg=accent, bg=style_bg,
        )
        self._quiz_word_label.pack(pady=(20, 5))

        # Contador de palabras pendientes.
        self._quiz_due_label = tk.Label(
            self._quiz_frame, text="", font=small_font, fg="#888888", bg=style_bg,
        )
        self._quiz_due_label.pack(pady=(0, 15))

        # Botón "Show Answer" (azul, prominente).
        self._quiz_show_btn = tk.Button(
            self._quiz_frame, text="Show Answer", font=label_font,
            fg="white", bg=accent, activebackground="#3a8eef",
            relief=tk.FLAT, padx=30, pady=8,
            command=self._handle_show_answer,
        )
        self._quiz_show_btn.pack(pady=(10, 15))

        # Frame de respuesta (oculto hasta que se pulsa "Show Answer").
        self._quiz_answer_frame = tk.Frame(self._quiz_frame, bg=style_bg)

        # Definición ES en la respuesta (primero, como en el modo normal).
        tk.Label(
            self._quiz_answer_frame, text="Definición (ES):", font=small_font,
            fg="#888888", bg=style_bg, anchor="w",
        ).pack(fill=tk.X, pady=(0, 2))
        # tk.Text de solo lectura: permite seleccionar y copiar el texto,
        # a diferencia de un Label. state=DISABLED impide editar.
        self._quiz_def_es_text = tk.Text(
            self._quiz_answer_frame, height=3, font=label_font,
            fg=style_fg, bg=entry_bg, wrap=tk.WORD, relief=tk.FLAT,
            padx=5, pady=5,
        )
        self._quiz_def_es_text.pack(fill=tk.X, pady=(0, 8))
        self._quiz_def_es_text.config(state=tk.DISABLED)

        # Definición EN en la respuesta.
        tk.Label(
            self._quiz_answer_frame, text="Definition:", font=small_font,
            fg="#888888", bg=style_bg, anchor="w",
        ).pack(fill=tk.X, pady=(0, 2))
        self._quiz_def_text = tk.Text(
            self._quiz_answer_frame, height=3, font=label_font,
            fg=style_fg, bg=entry_bg, wrap=tk.WORD, relief=tk.FLAT,
            padx=5, pady=5,
        )
        # fill=BOTH + expand=True: esta caja crece para ocupar el espacio
        # vertical sobrante, igual que la definición EN en modo normal.
        self._quiz_def_text.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        self._quiz_def_text.config(state=tk.DISABLED)

        # Contexto en la respuesta (también caja de texto de solo lectura).
        tk.Label(
            self._quiz_answer_frame, text="Context:", font=small_font,
            fg="#888888", bg=style_bg, anchor="w",
        ).pack(fill=tk.X, pady=(0, 2))
        self._quiz_context_text = tk.Text(
            self._quiz_answer_frame, height=2, font=label_font,
            fg="#cccccc", bg=entry_bg, wrap=tk.WORD, relief=tk.FLAT,
            padx=5, pady=5,
        )
        self._quiz_context_text.pack(fill=tk.X, pady=(0, 12))
        self._quiz_context_text.config(state=tk.DISABLED)

        # Frame con los 4 botones de calificación SRS.
        quiz_rating_frame = tk.Frame(self._quiz_answer_frame, bg=style_bg)
        quiz_rating_frame.pack(pady=(5, 0))

        # Cada botón tiene un color que indica su significado visual.
        rating_buttons = [
            ("Again", "#d9534f", "#c9302c", 1),   # Rojo: no la recordaba.
            ("Hard", "#f0ad4e", "#eea236", 3),     # Amarillo: costó recordarla.
            ("Good", "#5cb85c", "#4cae4c", 4),     # Verde: la recordaba bien.
            ("Easy", "#5bc0de", "#46b8da", 5),     # Azul: fue muy fácil.
        ]
        for text, bg_color, active_bg, quality in rating_buttons:
            tk.Button(
                quiz_rating_frame, text=text, font=label_font,
                fg="#1a1a2e", bg=bg_color, activebackground=active_bg,
                activeforeground="#1a1a2e",
                relief=tk.FLAT, padx=12, pady=5,
                command=lambda q=quality: self._handle_rate(q),
            ).pack(side=tk.LEFT, padx=(0, 8))

        # Frame para "No more reviews!" con fecha y botón (oculto por defecto).
        self._quiz_empty_frame = tk.Frame(self._quiz_frame, bg=style_bg)

        # Mensaje principal: "Repaso completado".
        self._quiz_empty_label = tk.Label(
            self._quiz_empty_frame, text="", font=label_font,
            fg="#66bb6a", bg=style_bg,
        )
        self._quiz_empty_label.pack(pady=(30, 5))

        # Fecha del próximo repaso.
        self._quiz_next_review_label = tk.Label(
            self._quiz_empty_frame, text="", font=small_font,
            fg="#888888", bg=style_bg,
        )
        self._quiz_next_review_label.pack(pady=(0, 15))

        # Botón "Quiz Again": permite repasar ignorando las fechas.
        self._quiz_again_btn = tk.Button(
            self._quiz_empty_frame, text="Quiz Again", font=label_font,
            fg="#1a1a2e", bg="#f0ad4e", activebackground="#eea236",
            activeforeground="#1a1a2e",
            relief=tk.FLAT, padx=20, pady=5,
            command=self._handle_quiz_force_start,
        )
        self._quiz_again_btn.pack(pady=(0, 5))

        # --- Dropdown de autocompletado ---
        # Toplevel es una ventana secundaria. overrideredirect(True) elimina
        # la barra de título para que parezca un menú desplegable flotante.
        # withdraw() la oculta hasta que haya sugerencias que mostrar.
        self._ac_toplevel = tk.Toplevel(self._root)
        self._ac_toplevel.overrideredirect(True)
        self._ac_toplevel.withdraw()

        # Listbox con las sugerencias, estilizado para el tema oscuro.
        self._ac_listbox = tk.Listbox(
            self._ac_toplevel, font=label_font, fg=style_fg, bg=entry_bg,
            selectbackground=accent, selectforeground="white",
            relief=tk.FLAT, borderwidth=1, highlightthickness=0,
            activestyle="none",
        )
        self._ac_listbox.pack(fill=tk.BOTH, expand=True)

        # Bindings del listbox:
        # Un solo clic, Enter o doble-clic seleccionan la palabra y disparan búsqueda.
        # <ButtonRelease-1> (soltar el clic) es más fiable que <Button-1> porque
        # en el momento del release la selección del listbox ya está actualizada.
        self._ac_listbox.bind("<ButtonRelease-1>", self._on_ac_listbox_select)
        self._ac_listbox.bind("<Return>", self._on_ac_listbox_select)
        self._ac_listbox.bind("<Double-Button-1>", self._on_ac_listbox_select)
        # Escape cierra el dropdown y devuelve el foco al entry.
        self._ac_listbox.bind("<Escape>", lambda e: self._ac_close_and_focus_entry())
        # Up en el primer item: volver al entry.
        self._ac_listbox.bind("<Up>", self._on_ac_listbox_up)

    def _setup_markdown_tags(self) -> None:
        """Configura los tags de formato Markdown en el widget de definición.

        En tkinter, un "tag" es un nombre que se asocia a un estilo visual.
        Cuando insertamos texto con text_widget.insert(END, "hola", "bold"),
        el tag "bold" aplica la fuente en negrita a ese trozo de texto.
        Aquí definimos qué aspecto tiene cada tag.
        """
        t = self._definition_text
        base_size = 10

        # tag_configure() define el estilo visual de cada tag.
        t.tag_configure("bold", font=("Helvetica", base_size, "bold"))
        t.tag_configure("italic", font=("Helvetica", base_size, "italic"))
        # "Courier" es una fuente monoespaciada (todas las letras miden igual),
        # ideal para mostrar código.
        t.tag_configure("code", font=("Courier", base_size), foreground="#ce9178",
                        background="#1e1e1e")
        # Los encabezados h1, h2, h3 usan tamaños progresivamente más grandes.
        t.tag_configure("h1", font=("Helvetica", base_size + 4, "bold"),
                        foreground="#4a9eff")
        t.tag_configure("h2", font=("Helvetica", base_size + 2, "bold"),
                        foreground="#4a9eff")
        t.tag_configure("h3", font=("Helvetica", base_size + 1, "bold"),
                        foreground="#82aaff")
        # lmargin1/lmargin2: margen izquierdo (primera línea / líneas siguientes).
        t.tag_configure("blockquote", foreground="#888888",
                        lmargin1=20, lmargin2=20)
        t.tag_configure("list_bullet", foreground="#e0e0e0",
                        lmargin1=15, lmargin2=25)

    def _on_text_modified(self, event: tk.Event) -> None:
        """Se ejecuta cuando cambia el contenido de cualquier campo de texto.

        <<Modified>> se dispara cada vez que el widget Text pasa de "no
        modificado" a "modificado". Tras procesarlo, reseteamos la bandera
        con edit_modified(False) para que el evento pueda volver a dispararse.

        Si el cambio fue programático (ej: display_result rellenando campos),
        la bandera _updating_display está activa y no hacemos nada.

        Args:
            event: Evento de tkinter que contiene el widget que cambió.
        """
        # event.widget es el Text que disparó el evento.
        widget = event.widget
        # Solo actuar si el widget realmente se marcó como modificado.
        if widget.edit_modified():
            # Resetear la bandera para que el evento pueda volver a dispararse.
            widget.edit_modified(False)
            # Ignorar cambios programáticos (ej: display_result()).
            if not self._updating_display:
                self._enable_save()

    def _enable_save(self) -> None:
        """Activa el botón Save cuando el usuario edita cualquier campo.

        Solo lo activa si hay una palabra en la cabecera (no tendría sentido
        guardar si no hay palabra). Cambia el estado visual del botón a verde.
        """
        word = self._word_label.cget("text")
        if word and self._save_button.cget("state") != "normal":
            self._save_button.config(state=tk.NORMAL, bg="#5cb85c", fg="#1a1a2e")

    def _toggle_preview(self) -> None:
        """Alterna entre modo edición y modo preview Markdown.

        - Modo edición: se ve el texto crudo con los asteriscos, etc.
        - Modo preview: se ve el texto renderizado con negrita, cursiva, etc.
        El usuario puede alternar pulsando el botón "Preview"/"Edit".
        """
        # Activar bandera para que los cambios programáticos no activen Save.
        self._updating_display = True
        if self._preview_mode:
            # Volver a modo edición: restaurar el texto original (sin formato).
            self._preview_mode = False
            self._preview_btn.config(text="Preview", fg="#888888")
            self._definition_text.config(state=tk.NORMAL)  # Habilitar edición.
            self._definition_text.delete("1.0", tk.END)
            self._definition_text.insert("1.0", self._raw_definition)
        else:
            # Entrar en preview: guardar el texto crudo y mostrar con formato.
            self._raw_definition = self._definition_text.get("1.0", tk.END).strip()
            self._preview_mode = True
            self._preview_btn.config(text="Edit", fg=self._accent)
            self._definition_text.config(state=tk.NORMAL)  # Para poder escribir en él.
            _render_markdown(self._definition_text, self._raw_definition)
            self._definition_text.config(state=tk.DISABLED)  # Bloquear edición en preview.
        self._definition_text.edit_modified(False)
        self._updating_display = False

    # ====================================================================
    # MÉTODOS DE AUTOCOMPLETADO
    # ====================================================================

    def _on_entry_keyrelease(self, event: tk.Event) -> None:
        """Se ejecuta al soltar una tecla en el campo de búsqueda.

        Implementa un debounce de 150ms: cancela la consulta anterior
        y programa una nueva. Así no se consulta la BD mientras el
        usuario sigue escribiendo rápido.

        Args:
            event: Evento de tkinter con información de la tecla pulsada.
        """
        # Ignorar teclas especiales que ya tienen su propio binding.
        if event.keysym in ("Return", "Escape", "Up", "Down"):
            return

        # Cancelar el after() pendiente si hay uno (debounce).
        if self._ac_after_id is not None:
            self._root.after_cancel(self._ac_after_id)
            self._ac_after_id = None

        text = self._entry.get().strip()
        # Solo buscar sugerencias con 2+ caracteres y fuera del modo quiz.
        if len(text) >= 2 and not self._quiz_mode:
            self._ac_after_id = self._root.after(150, self._do_autocomplete)
        else:
            self._hide_autocomplete()

    def _on_entry_down(self, event: tk.Event) -> None:
        """Al pulsar Down en el entry, mueve el foco al listbox si está visible.

        Args:
            event: Evento de tkinter.
        """
        # winfo_viewable() devuelve True si la ventana está visible en pantalla.
        if self._ac_toplevel.winfo_viewable():
            self._ac_listbox.focus_set()
            # Seleccionar el primer item del listbox.
            if self._ac_listbox.size() > 0:
                self._ac_listbox.selection_clear(0, tk.END)
                self._ac_listbox.selection_set(0)
                self._ac_listbox.activate(0)

    def _do_autocomplete(self) -> None:
        """Consulta el callback de autocompletado y muestra/oculta el dropdown."""
        self._ac_after_id = None
        if not self._on_autocomplete:
            return
        text = self._entry.get().strip()
        if len(text) < 2:
            self._hide_autocomplete()
            return
        words = self._on_autocomplete(text)
        if words:
            self._show_autocomplete(words)
        else:
            self._hide_autocomplete()

    def _show_autocomplete(self, words: list[str]) -> None:
        """Muestra el dropdown de sugerencias debajo del campo de búsqueda.

        Calcula la posición a partir de las coordenadas del entry y
        rellena el listbox con las palabras sugeridas.

        Args:
            words: Lista de palabras sugeridas por la BD.
        """
        # Calcular posición: justo debajo del entry, mismo ancho.
        x = self._entry.winfo_rootx()
        y = self._entry.winfo_rooty() + self._entry.winfo_height()
        width = self._entry.winfo_width()

        # Limpiar y rellenar el listbox.
        self._ac_listbox.delete(0, tk.END)
        for w in words:
            self._ac_listbox.insert(tk.END, w)

        # Ajustar la altura del listbox al número de items (máximo 10).
        num_items = min(len(words), 10)
        self._ac_listbox.config(height=num_items)

        # Posicionar y mostrar la ventana flotante.
        self._ac_toplevel.geometry(f"{width}x{num_items * 22}+{x}+{y}")
        self._ac_toplevel.deiconify()
        # Elevar sobre otras ventanas para que no quede detrás.
        self._ac_toplevel.lift()

    def _hide_autocomplete(self) -> None:
        """Oculta el dropdown de autocompletado."""
        self._ac_toplevel.withdraw()

    def _hide_autocomplete_if_unfocused(self) -> None:
        """Oculta el dropdown solo si el foco NO está en el listbox.

        Se usa como callback retardado del <FocusOut> del entry. Así,
        si el usuario hizo clic en el listbox (que le roba el foco al entry),
        el dropdown no se cierra prematuramente.
        """
        try:
            focused = self._root.focus_get()
        except KeyError:
            # focus_get() puede lanzar KeyError si la ventana se cerró.
            focused = None
        if focused is not self._ac_listbox:
            self._hide_autocomplete()

    def _select_autocomplete(self, word: str) -> None:
        """Selecciona una palabra del dropdown: la pone en el entry y busca.

        Args:
            word: La palabra seleccionada por el usuario.
        """
        self._entry.delete(0, tk.END)
        self._entry.insert(0, word)
        self._hide_autocomplete()
        self._entry.focus_set()
        self._trigger_lookup()

    def _on_ac_listbox_select(self, event: tk.Event) -> None:
        """Se ejecuta al pulsar Enter o doble-clic en el listbox.

        Args:
            event: Evento de tkinter.
        """
        selection = self._ac_listbox.curselection()
        if selection:
            word = self._ac_listbox.get(selection[0])
            self._select_autocomplete(word)

    def _on_ac_listbox_up(self, event: tk.Event) -> None:
        """Al pulsar Up en el primer item del listbox, vuelve al entry.

        Args:
            event: Evento de tkinter.
        """
        selection = self._ac_listbox.curselection()
        # Si estamos en el primer item (índice 0), volver al entry.
        if selection and selection[0] == 0:
            self._ac_close_and_focus_entry()

    def _ac_close_and_focus_entry(self) -> None:
        """Cierra el dropdown y devuelve el foco al campo de búsqueda."""
        self._hide_autocomplete()
        self._entry.focus_set()

    def _trigger_lookup(self) -> None:
        """Lee la palabra del campo de entrada y dispara la búsqueda.

        Se ejecuta cuando el usuario pulsa Enter o el botón "Lookup".
        """
        # Ocultar el dropdown de autocompletado al iniciar la búsqueda.
        self._hide_autocomplete()
        word = self._entry.get().strip()
        if word and self._on_lookup:
            # Mostrar "Searching..." mientras se busca.
            self._feedback_label.config(text="Searching...", fg="#888888")
            # update_idletasks() fuerza a tkinter a dibujar el cambio AHORA,
            # antes de que la búsqueda (que puede tardar) bloquee la interfaz.
            self._root.update_idletasks()
            # Llamar al callback de búsqueda (definido en app.py).
            self._on_lookup(word)

    def _poll_clipboard(self) -> None:
        """Monitoriza el portapapeles del sistema y auto-rellena al detectar cambio.

        Se ejecuta cada 800ms automáticamente. Si detecta que el usuario ha
        copiado una sola palabra (sin espacios, solo letras), la pone en el
        campo de búsqueda y lanza la búsqueda automáticamente.

        Esto permite copiar una palabra en cualquier programa y que VocabLoc
        la busque sin tener que escribirla manualmente.
        """
        # Si estamos en modo quiz, saltar la monitorización del portapapeles
        # para no interrumpir el flujo de repaso.
        if self._quiz_mode:
            self._root.after(_CLIPBOARD_POLL_MS, self._poll_clipboard)
            return

        # Si el checkbox "Pause clipboard" está marcado, no monitorizamos.
        # .get() devuelve el valor actual del BooleanVar (True o False).
        if not self._clipboard_paused.get():
            try:
                # clipboard_get() lee el contenido actual del portapapeles del sistema.
                current = self._root.clipboard_get()
            except tk.TclError:
                # TclError ocurre si el portapapeles está vacío o contiene datos
                # que no son texto (ej: una imagen).
                current = ""

            # Solo actuar si el portapapeles cambió respecto a la última vez.
            if current and current != self._last_clipboard:
                self._last_clipboard = current
                text = current.strip()
                # Filtros: solo buscar si es una sola palabra (sin espacios) y solo letras.
                # Esto evita buscar frases enteras, URLs, números, etc.
                if text and " " not in text and text.isalpha():
                    self._entry.delete(0, tk.END)       # Borrar el campo de búsqueda.
                    self._entry.insert(0, text)          # Escribir la palabra copiada.
                    self._trigger_lookup()               # Buscar automáticamente.

        # Programar la próxima comprobación dentro de 800ms.
        # after(ms, función) llama a la función después de N milisegundos.
        # Al llamarse a sí misma, crea un ciclo infinito de comprobaciones.
        self._root.after(_CLIPBOARD_POLL_MS, self._poll_clipboard)

    @staticmethod
    def _format_date_es(iso_str: str) -> str:
        """Convierte una fecha ISO 8601 a formato español DD/MM/YYYY HH:MM.

        Args:
            iso_str: Fecha en formato ISO (ej: "2026-02-07T14:30:00.123456").

        Returns:
            Fecha formateada (ej: "07/02/2026 14:30"), o cadena vacía si falla.
        """
        if not iso_str:
            return ""
        try:
            dt = datetime.fromisoformat(iso_str)
            return dt.strftime("%d/%m/%Y %H:%M")
        except (ValueError, TypeError):
            return ""

    def _handle_quiz_button(self) -> None:
        """Maneja el clic en el botón Quiz / Exit Quiz.

        Si no estamos en modo quiz, inicia el quiz llamando al callback.
        Si estamos en modo quiz, sale del modo quiz.
        """
        if self._quiz_mode:
            self._exit_quiz_mode()
        elif self._on_quiz_start:
            self._on_quiz_start()

    def enter_quiz_mode(
        self,
        word: str,
        definition: str,
        definition_es: str,
        context: str,
        due_count: int,
    ) -> None:
        """Entra en modo quiz mostrando una tarjeta de repaso.

        Oculta los widgets normales (definición, contexto, etc.) y muestra
        el overlay del quiz con la palabra como pregunta.

        Args:
            word: La palabra a repasar.
            definition: Definición en inglés (oculta hasta Show Answer).
            definition_es: Definición en español (oculta hasta Show Answer).
            context: Frase de contexto (oculta hasta Show Answer).
            due_count: Número total de palabras pendientes.
        """
        self._quiz_mode = True
        self._quiz_answer_shown = False
        self._quiz_current_word = word

        # Ocultar los widgets normales con grid_remove() (conserva config de grid).
        for widget, _grid_opts in self._normal_widgets:
            widget.grid_remove()

        # Configurar la tarjeta del quiz.
        self._quiz_word_label.config(text=word)
        self._quiz_due_label.config(text=f"{due_count} words due for review")

        # Rellenar las cajas de texto de solo lectura: habilitar → escribir → deshabilitar.
        for widget, content in [
            (self._quiz_def_es_text, definition_es),
            (self._quiz_def_text, definition),
            (self._quiz_context_text, context or "(no context)"),
        ]:
            widget.config(state=tk.NORMAL)
            widget.delete("1.0", tk.END)
            widget.insert("1.0", content)
            widget.config(state=tk.DISABLED)

        # Mostrar el botón "Show Answer" y ocultar la respuesta.
        self._quiz_show_btn.pack(pady=(10, 15))
        self._quiz_answer_frame.pack_forget()
        self._quiz_empty_frame.pack_forget()

        # Colocar el quiz frame en el espacio de los widgets normales.
        self._quiz_frame.grid(row=2, column=0, sticky="nsew", rowspan=9)

        # Cambiar el botón Quiz a "Exit Quiz" (rojo).
        self._quiz_button.config(
            text="Exit Quiz", bg="#d9534f", activebackground="#c9302c",
        )

        # Desactivar Save y Delete durante el quiz.
        self._save_button.config(state=tk.DISABLED, bg="#555555", fg="#888888")
        self._delete_button.config(state=tk.DISABLED, bg="#555555", fg="#888888")

    def _handle_show_answer(self) -> None:
        """Muestra la respuesta del quiz (definiciones + botones de rating)."""
        self._quiz_answer_shown = True
        # Ocultar "Show Answer" y mostrar el frame de respuesta.
        self._quiz_show_btn.pack_forget()
        self._quiz_answer_frame.pack(fill=tk.BOTH, expand=True, padx=10)

    def _handle_rate(self, quality: int) -> None:
        """Maneja la calificación de una tarjeta de quiz.

        Args:
            quality: Calificación del usuario (1=Again, 3=Hard, 4=Good, 5=Easy).
        """
        if self._on_quiz_rate and self._quiz_current_word:
            self._on_quiz_rate(self._quiz_current_word, quality)

    def _handle_quiz_force_start(self) -> None:
        """Maneja el clic en 'Quiz Again': repasa ignorando las fechas."""
        if self._on_quiz_force_start:
            self._on_quiz_force_start()

    def _exit_quiz_if_active(self) -> None:
        """Sale del modo quiz si está activo. Se llama al hacer clic en el campo de búsqueda."""
        if self._quiz_mode:
            self._exit_quiz_mode()

    def show_quiz_empty(self, next_review_date: str = "") -> None:
        """Muestra un mensaje indicando que no hay más tarjetas pendientes.

        Args:
            next_review_date: Fecha ISO del próximo repaso programado.
                Si está vacía, no se muestra la fecha.
        """
        self._quiz_answer_frame.pack_forget()
        self._quiz_show_btn.pack_forget()
        self._quiz_word_label.config(text="")
        self._quiz_due_label.config(text="")
        self._quiz_empty_label.config(text="No more reviews!\nAll caught up \u2714")

        # Mostrar la fecha del próximo repaso si la hay.
        if next_review_date:
            date_fmt = self._format_date_es(next_review_date)
            self._quiz_next_review_label.config(
                text=f"Pr\u00f3ximo repaso: {date_fmt}"
            )
        else:
            self._quiz_next_review_label.config(text="")

        self._quiz_empty_frame.pack(pady=(10, 0))

    def _exit_quiz_mode(self) -> None:
        """Sale del modo quiz y restaura la interfaz normal."""
        self._quiz_mode = False
        self._quiz_answer_shown = False
        self._quiz_current_word = ""

        # Resetear todos los hijos del quiz frame para que no queden
        # restos visibles al reentrar en modo quiz.
        self._quiz_show_btn.pack_forget()
        self._quiz_answer_frame.pack_forget()
        self._quiz_empty_frame.pack_forget()
        self._quiz_word_label.config(text="")
        self._quiz_due_label.config(text="")
        self._quiz_empty_label.config(text="")
        self._quiz_next_review_label.config(text="")

        # Ocultar el quiz frame.
        self._quiz_frame.grid_remove()

        # Restaurar los widgets normales con sus parámetros de grid originales.
        for widget, grid_opts in self._normal_widgets:
            widget.grid(**grid_opts)

        # Restaurar el botón Quiz a su estado normal (amarillo).
        self._quiz_button.config(
            text="Quiz", bg="#f0ad4e", activebackground="#eea236",
        )

    def display_result(
        self,
        word: str,
        definition: str = "",
        definition_es: str = "",
        phonetic: str = "",
        context: str = "",
        status_text: str = "",
        links: Optional[dict[str, str]] = None,
        is_existing: bool = False,
        date_added: str = "",
        date_modified: str = "",
    ) -> None:
        """Muestra el resultado de la búsqueda en la ventana.

        Rellena todos los campos de la interfaz con los datos recibidos.
        Se llama desde app.py después de que el controlador haga la búsqueda.

        Args:
            word: La palabra buscada.
            definition: Definición en inglés.
            definition_es: Definición en español.
            phonetic: Fonética de la palabra (ej: "/həˈloʊ/").
            context: Frase de contexto.
            status_text: Texto de estado (ej. "Reviewed 3 times").
            links: Diccionario de enlaces externos {nombre: url}.
            is_existing: Si True, deshabilita el botón de guardar
                         (porque la palabra ya está en la BD).
            date_added: Fecha de alta en formato ISO 8601.
            date_modified: Fecha de última modificación en formato ISO 8601.
        """
        # Actualizar las etiquetas de la cabecera.
        # .config(text=...) cambia el texto mostrado por un widget.
        self._word_label.config(text=word)
        self._phonetic_label.config(text=phonetic)
        self._status_label.config(text=status_text)

        # Actualizar las etiquetas de fechas (solo visibles para palabras existentes).
        added_fmt = self._format_date_es(date_added)
        modified_fmt = self._format_date_es(date_modified)
        self._date_added_label.config(
            text=f"Alta: {added_fmt}" if added_fmt else ""
        )
        self._date_modified_label.config(
            text=f"Modificado: {modified_fmt}" if modified_fmt else ""
        )

        # Si estábamos en modo preview, volver al modo edición.
        if self._preview_mode:
            self._preview_mode = False
            self._preview_btn.config(text="Preview", fg="#888888")
            self._definition_text.config(state=tk.NORMAL)

        # Activar la bandera para que _on_text_modified ignore los cambios
        # que vamos a hacer programáticamente (rellenar los campos).
        self._updating_display = True

        # Rellenar el campo de definición en inglés.
        self._raw_definition = definition
        self._definition_text.delete("1.0", tk.END)    # Borrar contenido anterior.
        self._definition_text.insert("1.0", definition) # Insertar el nuevo texto.

        # Rellenar el campo de definición en español.
        self._definition_es_text.delete("1.0", tk.END)
        self._definition_es_text.insert("1.0", definition_es)

        # Rellenar el campo de contexto.
        self._context_text.delete("1.0", tk.END)
        self._context_text.insert("1.0", context)

        # Resetear las banderas de modificación de cada widget y desactivar
        # la bandera de actualización programática.
        self._definition_text.edit_modified(False)
        self._definition_es_text.edit_modified(False)
        self._context_text.edit_modified(False)
        self._updating_display = False

        # Si la palabra ya existe en la BD:
        #   - Desactivar "Save" (no tiene sentido guardarla de nuevo).
        #   - Activar "Delete" (puede querer eliminarla).
        # Si es nueva: al revés.
        if is_existing:
            self._save_button.config(state=tk.DISABLED, bg="#555555", fg="#888888")
            self._delete_button.config(state=tk.NORMAL, bg="#d9534f", fg="#1a1a2e")
        else:
            self._save_button.config(state=tk.NORMAL, bg="#5cb85c", fg="#1a1a2e")
            self._delete_button.config(state=tk.DISABLED, bg="#555555", fg="#888888")

        # --- Reconstruir los enlaces externos (Linguee, Cambridge, etc.) ---
        # Primero eliminar los enlaces anteriores.
        # winfo_children() devuelve todos los widgets hijos del frame.
        for widget in self._links_frame.winfo_children():
            widget.destroy()

        self._links = links or {}
        for name, url in self._links.items():
            # Crear cada enlace como una etiqueta clicable (simula un hipervínculo).
            btn = tk.Label(
                self._links_frame, text=name, font=("Helvetica", 9, "underline"),
                fg="#4a9eff", bg="#2b2b2b", cursor="hand2",
            )
            btn.pack(side=tk.LEFT, padx=(0, 15))
            # bind() conecta el clic con _handle_link.
            # n=name, u=url capturan los valores actuales en la lambda
            # (sin esto, todas las lambdas usarían el último valor del bucle).
            btn.bind("<Button-1>", lambda e, n=name, u=url: self._handle_link(n, u))

        # Limpiar el mensaje de feedback.
        self._feedback_label.config(text="", fg="#888888")

    def show_feedback(self, message: str, color: str = "#66bb6a") -> None:
        """Muestra un mensaje de feedback temporal (desaparece en 2 segundos).

        Se usa para mostrar confirmaciones como "Saved!" o errores como
        "Already exists." tras pulsar el botón de guardar.

        Args:
            message: Texto a mostrar (ej. "Saved!").
            color: Color del texto (verde por defecto para éxito).
        """
        self._feedback_label.config(text=message, fg=color)
        self._save_button.config(state=tk.DISABLED, bg="#555555", fg="#888888")
        # after(2000, ...) ejecuta la lambda después de 2000ms (2 segundos)
        # para borrar el mensaje automáticamente.
        self._root.after(2000, lambda: self._feedback_label.config(text="", fg="#888888"))

    def _handle_save(self) -> None:
        """Maneja el evento de guardar cuando el usuario pulsa "Save".

        Lee los valores actuales de todos los campos de la interfaz y
        los pasa al callback on_save (definido en app.py).
        """
        # Si estamos en modo preview, usar el texto crudo guardado
        # (porque el widget muestra texto renderizado, no editable).
        if self._preview_mode:
            definition = self._raw_definition
        else:
            definition = self._definition_text.get("1.0", tk.END).strip()
        # .cget("text") lee el texto actual de una etiqueta (Label).
        word = self._word_label.cget("text")
        definition_es = self._definition_es_text.get("1.0", tk.END).strip()
        context = self._context_text.get("1.0", tk.END).strip()
        # Llamar al callback que se encargará de guardar en la base de datos.
        if self._on_save:
            self._on_save(word, definition, definition_es, context)

    def _handle_delete(self) -> None:
        """Maneja el evento de eliminar cuando el usuario pulsa "Delete".

        Muestra un diálogo de confirmación antes de eliminar para evitar
        borrados accidentales. Si el usuario confirma, llama al callback
        on_delete (definido en app.py).
        """
        word = self._word_label.cget("text")
        if not word:
            return
        # messagebox.askyesno() muestra un diálogo con botones "Sí" y "No".
        # Devuelve True si el usuario pulsa "Sí", False si pulsa "No".
        confirmed = messagebox.askyesno(
            "Confirm deletion",
            f"Delete '{word}' from your vocabulary?",
        )
        if confirmed and self._on_delete:
            self._on_delete(word)

    def _search_definition_en(self) -> None:
        """Busca la definición en inglés y actualiza la caja de texto.

        Se ejecuta al pulsar el botón de búsqueda junto a "Definition:".
        Lee la palabra de la cabecera y pide una nueva definición en inglés
        al callback on_search_en. Si obtiene resultado, reemplaza el contenido.
        """
        word = self._word_label.cget("text")
        if not word or not self._on_search_en:
            return
        self._feedback_label.config(text="Searching EN...", fg="#888888")
        self._root.update_idletasks()
        result = self._on_search_en(word)
        if result:
            # Salir de preview si estaba activo.
            if self._preview_mode:
                self._preview_mode = False
                self._preview_btn.config(text="Preview", fg="#888888")
                self._definition_text.config(state=tk.NORMAL)
            self._raw_definition = result
            self._definition_text.delete("1.0", tk.END)
            self._definition_text.insert("1.0", result)
            self._feedback_label.config(text="", fg="#888888")
        else:
            self._feedback_label.config(text="No EN definition found.", fg="#ff6b6b")
            self._root.after(2000, lambda: self._feedback_label.config(text="", fg="#888888"))

    def _search_definition_es(self) -> None:
        """Busca la definición en español y actualiza la caja de texto.

        Se ejecuta al pulsar el botón de búsqueda junto a "Definición (ES):".
        Lee la palabra de la cabecera y la definición en inglés actual,
        y pide una nueva definición en español al callback on_search_es.
        """
        word = self._word_label.cget("text")
        if not word or not self._on_search_es:
            return
        # Pasar también la definición en inglés actual por si necesita traducirla.
        if self._preview_mode:
            definition_en = self._raw_definition
        else:
            definition_en = self._definition_text.get("1.0", tk.END).strip()
        self._feedback_label.config(text="Searching ES...", fg="#888888")
        self._root.update_idletasks()
        result = self._on_search_es(word, definition_en)
        if result:
            self._definition_es_text.delete("1.0", tk.END)
            self._definition_es_text.insert("1.0", result)
            self._feedback_label.config(text="", fg="#888888")
        else:
            self._feedback_label.config(text="No ES definition found.", fg="#ff6b6b")
            self._root.after(2000, lambda: self._feedback_label.config(text="", fg="#888888"))

    def _handle_link(self, name: str, url: str) -> None:
        """Maneja el clic en un enlace externo (Linguee, Cambridge, etc.).

        Args:
            name: Nombre del diccionario.
            url: URL a abrir en el navegador.
        """
        if self._on_open_link:
            self._on_open_link(name, url)

    def run(self) -> None:
        """Inicia el mainloop de tkinter.

        mainloop() es un bucle infinito que mantiene la ventana abierta,
        escucha eventos (clics, teclas, etc.) y llama a los handlers
        correspondientes. El programa se queda "parado" aquí hasta que
        el usuario cierra la ventana.
        """
        self._root.mainloop()
