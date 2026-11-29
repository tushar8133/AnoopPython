import tkinter as tk   
import time
from tkinter import messagebox
from window import (
    call_in_ui_thread,
    window,
    getCurrentTabInstance,
    run_command_exclusive,
)
from connection import connection
from vnasettings import vnasetting
from common import APP_COLORS

class CalStatus:
    def __init__(self, container):
        
        btnCalStatus = tk.Button(container)
        self.btnCalStatus = btnCalStatus
        btnCalStatus["bg"] = APP_COLORS["control_bg"]
        btnCalStatus["fg"] = APP_COLORS["text"]
        btnCalStatus.place(relx=1.0, rely=.05, x=-12, y=30, width=90, height=25, anchor='ne')
        btnCalStatus["text"] = "CAL STATS"
        btnCalStatus["command"] = lambda: run_command_exclusive(self.check)

        GButton_417 = tk.Button(container)
        GButton_417["justify"] = "center"
        GButton_417["bg"] = APP_COLORS["preset_bg"]
        GButton_417["fg"] = APP_COLORS["text"]
        GButton_417["text"] = "PRESET"
        GButton_417.place(relx=1.0, rely=.05, x=-12, y=0, width=90, height=25, anchor='ne')
        GButton_417["command"] = lambda: run_command_exclusive(self.presetAndCheck)

    def presetAndCheck(self):
        if self.check() and not messagebox.askyesno(
            "Calibration Warning",
            "PRESET will erase the current calibration and recalibration will be required. Are you sure you want to proceed ?",
        ):
            return

        self.preset()
        vnasetting.after_preset()
        self.check()

    @staticmethod
    def _log(box, message):
        log = getattr(box, "log", None)
        if log is None:
            print(message)
        else:
            call_in_ui_thread(log.text, message)
        
    def check(self, wait_for_opc=False):
        box = getCurrentTabInstance()
        if wait_for_opc:
            x = connection.query_when_operation_complete("SENS1:CORR:STAT?")
            send_command = connection.send_when_operation_complete
        else:
            connection.send("SENS1:CORR:STAT?")
            x = connection.receive()
            send_command = connection.send
        if x == "1":
            self._log(box, 'Status is 1')
            call_in_ui_thread(
                self.btnCalStatus.configure,
                bg=APP_COLORS["accent"],
                fg=APP_COLORS["text"],
                text="Cal ON",
            )
        else:
            self._log(box, 'Status is NOT 1')
            call_in_ui_thread(
                self.btnCalStatus.configure,
                bg=APP_COLORS["danger_bg"],
                fg=APP_COLORS["danger_text"],
                text="Cal OFF",
            )
        send_command("RTL")
        return x == "1"

    def preset(self):
        box = getCurrentTabInstance()
        self._log(box, "Preset in progress. Please wait...")
        connection.send(":SYSTem:PRESet")
        time.sleep(3)
        self._log(box, "Preset Complete!")
        connection.send("RTL")

calstatus = CalStatus(window)
# calstatus.check()
