import tkinter as tk               
from tkinter import ttk
from queue import Empty, Queue
from threading import Thread
import traceback
from common import APP_COLORS

window = tk.Tk()
window.title("Material Measurement")
width = 900
height = 650
screenwidth = window.winfo_screenwidth()
screenheight = window.winfo_screenheight()
left = max(0, (screenwidth - width) // 2)
top = max(0, (screenheight - height) // 2)
window.geometry(f"{width}x{height}+{left}+{top}")
window.minsize(900, 700)
window.configure(bg=APP_COLORS["app_bg"])
window.grid_rowconfigure(0, weight=1)
window.grid_columnconfigure(0, weight=1)

window.option_add("*Frame.background", APP_COLORS["panel_bg"])
window.option_add("*Labelframe.background", APP_COLORS["panel_bg"])
window.option_add("*Label.background", APP_COLORS["panel_bg"])
window.option_add("*Label.foreground", APP_COLORS["text"])
window.option_add("*Button.background", APP_COLORS["control_bg"])
window.option_add("*Button.foreground", APP_COLORS["text"])
window.option_add("*Button.activeBackground", APP_COLORS["control_active"])
window.option_add("*Button.activeForeground", APP_COLORS["text"])
window.option_add("*Entry.background", APP_COLORS["surface"])
window.option_add("*Entry.foreground", APP_COLORS["text"])
window.option_add("*Entry.insertBackground", APP_COLORS["text"])
window.option_add("*Text.background", APP_COLORS["surface"])
window.option_add("*Text.foreground", APP_COLORS["text"])
window.option_add("*Text.insertBackground", APP_COLORS["text"])
window.option_add("*Scrollbar.troughColor", APP_COLORS["panel_bg"])

style = ttk.Style(window)
style.theme_use("clam")
style.configure("TFrame", background=APP_COLORS["app_bg"])
style.configure(
    "App.TNotebook",
    background=APP_COLORS["app_bg"],
    bordercolor=APP_COLORS["border"],
    lightcolor=APP_COLORS["border"],
    darkcolor=APP_COLORS["border"],
    relief="solid",
    borderwidth=1,
)
style.configure(
    "App.TNotebook.Tab",
    background=APP_COLORS["control_bg"],
    foreground=APP_COLORS["text"],
    bordercolor=APP_COLORS["border"],
    lightcolor=APP_COLORS["border"],
    darkcolor=APP_COLORS["border"],
    padding=(10, 5),
)
style.map(
    "App.TNotebook.Tab",
    background=[
        ("selected", APP_COLORS["accent"]),
        ("active", APP_COLORS["accent_hover"]),
    ],
    bordercolor=[
        ("selected", APP_COLORS["border_strong"]),
        ("!selected", APP_COLORS["border"]),
    ],
)

notebook = ttk.Notebook(window, style="App.TNotebook")
notebook.grid(row=0, column=0, sticky="nsew")

frame_connection = ttk.Frame(notebook)
frame_vna_settings = ttk.Frame(notebook)
frame_calibration = ttk.Frame(notebook)
frame_qmeasurement = ttk.Frame(notebook)
frame_commands = ttk.Frame(notebook)
frame_marker = ttk.Frame(notebook)
frame_livetrace = ttk.Frame(notebook)
frame_nrw = ttk.Frame(notebook)
frame_nrw_ori = ttk.Frame(notebook)
frame_nrw_ori_exp = ttk.Frame(notebook)


notebook.add(frame_connection, text ='Connection')
notebook.add(frame_vna_settings, text ='VNA Setting')
notebook.add(frame_calibration, text ='Calibration')
# notebook.add(frame_qmeasurement, text ='Q Measurement')
notebook.add(frame_livetrace, text ='Live Trace')
# notebook.add(frame_marker, text ='Set Marker')
# notebook.add(frame_commands, text ='Commands')
notebook.add(frame_nrw_ori, text ='WaveMAT')
notebook.add(frame_nrw_ori_exp, text ='WaveMAT Multi')

def setCurrentTabInstance(x):
    global currentTabInstance
    currentTabInstance = x

def getCurrentTabInstance():
    return currentTabInstance


_command_running = False
_ui_callbacks = Queue()


def call_in_ui_thread(callback, *args, **kwargs):
    _ui_callbacks.put((callback, args, kwargs))


def _process_ui_callbacks():
    try:
        while True:
            callback, args, kwargs = _ui_callbacks.get_nowait()
            callback(*args, **kwargs)
    except Empty:
        pass
    finally:
        window.after(20, _process_ui_callbacks)


window.after(20, _process_ui_callbacks)


def run_command_exclusive(action):
    global _command_running
    if _command_running:
        return

    _command_running = True
    buttons = []

    def collect_buttons(container):
        for child in container.winfo_children():
            if isinstance(child, tk.Button):
                buttons.append(child)
            collect_buttons(child)

    collect_buttons(frame_vna_settings)
    collect_buttons(frame_calibration)
    buttons.extend(
        child for child in window.winfo_children()
        if isinstance(child, tk.Button)
    )
    button_states = [(button, button.cget("state")) for button in buttons]

    try:
        for button, _ in button_states:
            button.configure(state=tk.DISABLED)
        window.update_idletasks()
        action()
    finally:
        try:
            for button, state in button_states:
                button.configure(state=state)
        finally:
            _command_running = False


def run_command_exclusive_async(action, on_error=None):
    global _command_running
    if _command_running:
        return

    _command_running = True
    buttons = []

    def collect_buttons(container):
        for child in container.winfo_children():
            if isinstance(child, tk.Button):
                buttons.append(child)
            collect_buttons(child)

    collect_buttons(notebook)
    buttons.extend(
        child for child in window.winfo_children()
        if isinstance(child, tk.Button)
    )
    button_states = [(button, button.cget("state")) for button in buttons]

    try:
        for button, _ in button_states:
            button.configure(state=tk.DISABLED)
        window.update_idletasks()
    except Exception:
        _command_running = False
        raise

    def restore_buttons():
        global _command_running
        try:
            for button, state in button_states:
                button.configure(state=state)
        finally:
            _command_running = False

    def run_action():
        try:
            action()
        except Exception as error:
            print("Background command failed:", error)
            traceback.print_exc()
            if on_error is not None:
                call_in_ui_thread(on_error, error)
        finally:
            call_in_ui_thread(restore_buttons)

    Thread(target=run_action, daemon=True).start()


def enableTabs(x):
    tab_count = len(notebook.tabs())
    for i in range(tab_count):
        status = 'normal' if (x == True or i in x) else 'disabled'
        notebook.tab(i, state=status)
