import tkinter as tk
from tkinter import messagebox
import time
from window import frame_calibration, run_command_exclusive_async, call_in_ui_thread
from connection import connection
from log import Log
from calstatus import calstatus
from common import APP_COLORS

class Calibration:
    def __init__(self):
        frame_calibration.grid_rowconfigure(0, weight=1)
        frame_calibration.grid_columnconfigure(0, weight=1)

        panel = tk.Frame(frame_calibration, padx=20, pady=20)
        panel.grid(row=0, column=0, sticky="nsew")

        panel.grid_columnconfigure(0, weight=1)
        panel.grid_columnconfigure(1, weight=1)
        panel.grid_rowconfigure(0, weight=0)
        panel.grid_rowconfigure(1, weight=0, minsize=150)
        panel.grid_rowconfigure(2, weight=0)
        panel.grid_rowconfigure(3, weight=1)

        top_row = tk.Frame(panel)
        top_row.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        btnStartCal = tk.Button(
            top_row,
            text="Start WG Cal",
            width=18,
            command=lambda: self.run_exclusive(self.calibration),
        )
        self.btnStartCal = btnStartCal
        btnStartCal.grid(row=0, column=0, padx=(0, 8))

        btnAbortCal = tk.Button(
            top_row,
            text="Abort Cal",
            width=18,
            command=self.confirm_abort_calibration,
        )
        self.btnAbortCal = btnAbortCal
        btnAbortCal.grid(row=0, column=1)

        port1 = tk.LabelFrame(panel, text="Port 1", borderwidth=1, relief="groove", height=150)
        port1.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 12))
        port1.grid_propagate(False)
        port1.grid_rowconfigure((0, 1, 2), weight=1)
        port1.grid_columnconfigure(0, weight=1)

        port2 = tk.LabelFrame(panel, text="Port 2", borderwidth=1, relief="groove", height=150)
        port2.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(0, 12))
        port2.grid_propagate(False)
        port2.grid_rowconfigure((0, 1, 2), weight=1)
        port2.grid_columnconfigure(0, weight=1)

        btnOpen1 = tk.Button(
            port1,
            text="1/8 SHORT",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P1short1_8),
        )
        self.btnOpen1 = btnOpen1
        btnOpen1.grid(row=0, column=0, pady=3)

        btnShort1 = tk.Button(
            port1,
            text="3/8 SHORT",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P1short3_8),
        )
        self.btnShort1 = btnShort1
        btnShort1.grid(row=1, column=0, pady=3)

        btnLoad1 = tk.Button(
            port1,
            text="LOAD",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P1load),
        )
        self.btnLoad1 = btnLoad1
        btnLoad1.grid(row=2, column=0, pady=3)

        btnOpen2 = tk.Button(
            port2,
            text="1/8 SHORT",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P2short1_8),
        )
        self.btnOpen2 = btnOpen2
        btnOpen2.grid(row=0, column=0, pady=3)

        btnShort2 = tk.Button(
            port2,
            text="3/8 SHORT",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P2short3_8),
        )
        self.btnShort2 = btnShort2
        btnShort2.grid(row=1, column=0, pady=3)

        btnLoad2 = tk.Button(
            port2,
            text="LOAD",
            width=18,
            height=1,
            command=lambda: self.run_exclusive(self.P2load),
        )
        self.btnLoad2 = btnLoad2
        btnLoad2.grid(row=2, column=0, pady=3)

        actions_frame = tk.Frame(panel)
        actions_frame.grid(row=2, column=0, columnspan=2, sticky="n", pady=(0, 12))
        actions_frame.grid_columnconfigure(0, weight=1)

        thru_frame = tk.LabelFrame(actions_frame, text="Thru", borderwidth=1, relief="groove")
        thru_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        thru_frame.grid_columnconfigure(0, weight=1)

        apply_frame = tk.LabelFrame(actions_frame, text="Apply Cal", borderwidth=1, relief="groove")
        apply_frame.grid(row=1, column=0, sticky="ew")
        apply_frame.grid_columnconfigure(0, weight=1)

        btnCalibration = tk.Button(
            thru_frame,
            text="THRU",
            width=18,
            command=lambda: self.run_exclusive(self.thru),
        )
        self.btnCalibration = btnCalibration
        btnCalibration.grid(row=0, column=0, pady=(10, 10), padx=20)

        btnApplyCal = tk.Button(
            apply_frame,
            text="APPLY CAL",
            width=18,
            command=lambda: self.run_exclusive(self.apply_calibration),
        )
        self.btnApplyCal = btnApplyCal
        btnApplyCal.grid(row=0, column=0, pady=(10, 10), padx=20)

        self.log = Log(panel, mode="grid", row=3, column=0, columnspan=2)

    def run_exclusive(self, action):
        run_command_exclusive_async(action, on_error=self.report_command_error)

    def confirm_abort_calibration(self):
        if calstatus.check() and not messagebox.askyesno(
            "Calibration Warning",
            "Abort Cal will erase the current calibration and recalibration will be required. Are you sure you want to proceed ?",
        ):
            return

        self.run_exclusive(self.abort_calibration)

    def report_command_error(self, error):
        self.log.text(f"Calibration command failed: {error}")

    @staticmethod
    def set_button_color(button, color):
        call_in_ui_thread(button.configure, bg=color)

    def log_message(self, message):
        call_in_ui_thread(self.log.text, message)

    def calibration(self):
        self.set_button_color(self.btnStartCal, APP_COLORS["accent"])
        connection.send_when_operation_complete("SENS1:CORR:COEF:FULL2")
        connection.send_when_operation_complete("SENS1:CORR:COEF:PORT12:FULL2")
        time.sleep(.2)
        connection.send_when_operation_complete("SENS1:CORR:COLL:METH SSLT")
        time.sleep(.2)
        connection.send_when_operation_complete("SENS1:CORR:COLL:LINE WAVE")
        self.log_message("Connect 1/8 waveguide SHORT at port 1 ?")
        time.sleep(1.2)

    def P1short1_8(self):
        self.set_button_color(self.btnOpen1, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT1:SHORT1")
        self.set_button_color(self.btnOpen1, APP_COLORS["accent"])
        self.log_message("Connect 3/8 waveguide SHORT at port 1 ?")
        time.sleep(3)

    def P1short3_8(self):
        self.set_button_color(self.btnShort1, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT1:SHORT2")
        self.set_button_color(self.btnShort1, APP_COLORS["accent"])
        self.log_message("Connect waveguide LOAD at Port1 ?")
        time.sleep(3)

    def P1load(self):
        self.set_button_color(self.btnLoad1, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT1:LOAD1")
        self.set_button_color(self.btnLoad1, APP_COLORS["accent"])
        self.log_message("Connect 1/8 waveguide SHORT at port 2 ?")
        time.sleep(3)

    def P2short1_8(self):
        self.set_button_color(self.btnOpen2, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT2:SHORT1")
        self.set_button_color(self.btnOpen2, APP_COLORS["accent"])
        self.log_message("Connect 3/8 waveguide SHORT at port 2 ?")
        time.sleep(3)

    def P2short3_8(self):
        self.set_button_color(self.btnShort2, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT2:SHORT2")
        self.set_button_color(self.btnShort2, APP_COLORS["accent"])
        self.log_message("Connect waveguide LOAD at Port2 ?")
        time.sleep(3)

    def P2load(self):
        self.set_button_color(self.btnLoad2, APP_COLORS["control_bg"])
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT2:LOAD1")
        self.set_button_color(self.btnLoad2, APP_COLORS["accent"])
        self.log_message("Connect THRU Port 1-2 ?")
        time.sleep(3)

    def thru(self):
        self.set_button_color(self.btnCalibration, APP_COLORS["control_bg"])
        self.log_message("Apply Cal")
        connection.send_when_operation_complete("SENS1:CORR:COLL:PORT12:THRU")
        self.set_button_color(self.btnCalibration, APP_COLORS["accent"])
        time.sleep(5)

    def caldone(self):
        connection.send_when_operation_complete("SENS1:CORR:COLL:SAVE")
        time.sleep(3)
        connection.send_when_operation_complete("RTL")
        self.reset_calibration_buttons()
        self.log_message("Calibration applied successfully.")

    def apply_calibration(self):
        self.set_button_color(self.btnApplyCal, APP_COLORS["control_bg"])
        self.caldone()
        calstatus.check(wait_for_opc=True)
        self.set_button_color(self.btnApplyCal, APP_COLORS["accent"])

    def abort_calibration(self):
        self.log_message("Aborting calibration...")

        connection.send_when_operation_complete("*ABOR")
        connection.send_when_operation_complete("SENS1:CORR:STAT OFF")
        connection.send_when_operation_complete(":SENS1:ABOR")

        default_bg = APP_COLORS["control_bg"]
        self.reset_calibration_buttons(default_bg)

        self.log_message("Calibration aborted and reset.")
        connection.send_when_operation_complete("RTL")
        calstatus.check(wait_for_opc=True)

    def reset_calibration_buttons(self, normal_bg=APP_COLORS["control_bg"]):
        buttons = (
            self.btnStartCal,
            self.btnOpen1,
            self.btnShort1,
            self.btnLoad1,
            self.btnOpen2,
            self.btnShort2,
            self.btnLoad2,
            self.btnCalibration,
            self.btnApplyCal,
        )
        for button in buttons:
            self.set_button_color(button, normal_bg)


calibration = Calibration()