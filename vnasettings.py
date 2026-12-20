import tkinter as tk
from tkinter import messagebox
from window import (
    frame_vna_settings,
    run_command_exclusive_async,
    call_in_ui_thread,
    window,
)
from connection import connection
from log import Log
from common import APP_COLORS, setCutOffFreq
from ORIG_NRW import nrw_ori
from ORIG_NRW_EXP import nrw_exp
import re
import math

class VnaSetting:

    def __init__(self):

        frame_vna_settings.grid_rowconfigure(0, weight=1)
        frame_vna_settings.grid_columnconfigure(0, weight=1)

        panel = tk.Frame(frame_vna_settings)
        panel.grid(row=0, column=0, sticky="nsew", padx=40, pady=(65, 20))
        panel.grid_rowconfigure(0, minsize=170, weight=0)
        panel.grid_rowconfigure(1, minsize=65, weight=0)
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        settings_panel = tk.LabelFrame(panel, text="VNA Settings", borderwidth=1, relief="groove")
        settings_panel.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        settings_panel.grid_columnconfigure(0, weight=1)
        settings_panel.grid_columnconfigure(1, weight=1)
        settings_panel.grid_columnconfigure(2, weight=1)
        settings_panel.grid_columnconfigure(3, weight=1)

        control_frame = tk.LabelFrame(
            panel,
            text="WaveGuide Bands",
            borderwidth=1,
            relief="groove",
        )
        control_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for column in range(5):
            control_frame.grid_columnconfigure(column, weight=1)

        self.log = Log(panel, mode="grid", row=2, column=0)

        self.ddOptions = [
            "WR187 (3.95 - 5.85) GHz",
            "WR137 (5.85 - 8.20) GHz",
            "WR90 (8.20 - 12.40) GHz",
            "WR62 (12.40 - 18) GHz",
            "WR42 (18.00 - 26.50) GHz",
        ]
        self.ddValue = tk.StringVar()
        self.ddValue.set("")
        self.ifbw_display_unit = "Hz"

        self.band_buttons = {}
        for index, band_option in enumerate(self.ddOptions):
            band_button = tk.Button(
                control_frame,
                text=band_option,
                width=18,
                command=lambda option=band_option: self.select_band(option),
            )
            band_button.grid(row=0, column=index, padx=4, pady=8)
            self.band_buttons[band_option] = band_button

        tkVNAset = tk.Button(
            settings_panel,
            text="Enter Setting",
            width=18,
            command=self.start,
        )
        tkVNAset.grid(row=2, column=0, columnspan=4, pady=(8, 4))

        self.ddValue.trace_add('write', self.ddListener)

        L_StartFr = tk.Label(
            settings_panel,
            text="Start Fr",
            bg=APP_COLORS["accent"],
            relief="groove",
            width=10,
        )
        L_StartFr.grid(row=0, column=0, pady=8)
        self.E_StartFr = tk.Entry(settings_panel, width=10, justify="center")
        self.E_StartFr.grid(row=0, column=1, pady=8)

        L_StopFr = tk.Label(
            settings_panel,
            text="Stop Fr",
            bg=APP_COLORS["accent"],
            relief="groove",
            width=10,
        )
        L_StopFr.grid(row=0, column=2, pady=8)
        self.E_StopFr = tk.Entry(settings_panel, width=10, justify="center")
        self.E_StopFr.grid(row=0, column=3, pady=8)

        self.L_Ifbw = tk.Label(
            settings_panel,
            text="IFBW (Hz)",
            bg=APP_COLORS["accent"],
            relief="groove",
            width=10,
        )
        self.L_Ifbw.grid(row=1, column=0, pady=8)
        self._updating_ifbw_entry = False
        self._ifbw_needs_normalization = False
        self.ifbw_var = tk.StringVar()
        self.E_Ifbw = tk.Entry(
            settings_panel,
            width=10,
            justify="center",
            textvariable=self.ifbw_var,
        )
        self.E_Ifbw.grid(row=1, column=1, pady=8)
        self.ifbw_var.trace_add("write", self.on_ifbw_changed)
        self.E_Ifbw.bind("<FocusOut>", self.normalize_ifbw_entry)
        self.E_Ifbw.bind("<Return>", self.normalize_ifbw_entry)

        L_Dp = tk.Label(
            settings_panel,
            text="Datapoint",
            bg=APP_COLORS["accent"],
            relief="groove",
            width=10,
        )
        L_Dp.grid(row=1, column=2, pady=8)
        self.E_Dp = tk.Entry(settings_panel, width=10, justify="center")
        self.E_Dp.grid(row=1, column=3, pady=8)

    def now(self):
        run_command_exclusive_async(
            self.read_frequency_limits,
            on_error=self.report_command_error,
        )

    def after_preset(self):
        self.clear_band_selection()
        self.read_frequency_limits()

    def clear_band_selection(self):
        self.ddValue.set("")
        nrw_ori.clear_waveguide_frequency_limits()
        nrw_exp.clear_waveguide_frequency_limits()
        for button in self.band_buttons.values():
            button.configure(bg=APP_COLORS["control_bg"])

    def read_frequency_limits(self):
        queries = (
            "SENS1:FREQ:STAR?",
            "SENS1:FREQ:STOP?",
            "SENS1:BWID?",
            "SENS1:SWEep:POINt?",
        )
        responses = []
        for query in queries:
            response = connection.query_when_operation_ready(query)
            if response is None:
                call_in_ui_thread(
                    self.log.text,
                    "VNA settings read failed; current field values were kept.",
                )
                return
            responses.append(response)

        start_frequency = self.format_frequency_for_entry(responses[0])
        stop_frequency = self.format_frequency_for_entry(responses[1])
        ifbw_hz = self.format_query_value(responses[2])
        datapoint = self.format_query_value(responses[3])
        if None in (start_frequency, stop_frequency, ifbw_hz, datapoint):
            call_in_ui_thread(
                self.log.text,
                "VNA returned invalid settings; current field values were kept.",
            )
            return

        start_value = float(start_frequency)
        stop_value = float(stop_frequency)
        ifbw_value = float(ifbw_hz)
        datapoint_value = float(datapoint)
        if (
            not all(math.isfinite(value) for value in (start_value, stop_value, ifbw_value, datapoint_value))
            or start_value >= stop_value
            or ifbw_value <= 0
            or datapoint_value <= 0
            or not datapoint_value.is_integer()
        ):
            call_in_ui_thread(
                self.log.text,
                "VNA returned inconsistent settings; current field values were kept.",
            )
            return

        ifbw, ifbw_unit = self.format_ifbw_for_entry(ifbw_value)
        call_in_ui_thread(
            self.update_settings_fields,
            (
                (self.E_StartFr, start_frequency),
                (self.E_StopFr, stop_frequency),
                (self.E_Ifbw, ifbw),
                (self.E_Dp, datapoint),
            ),
            ifbw_unit,
        )

    def update_settings_fields(self, values, ifbw_unit):
        self._updating_ifbw_entry = True
        try:
            for entry, value in values:
                entry.delete(0, tk.END)
                entry.insert(0, value)
        finally:
            self._updating_ifbw_entry = False
        self._ifbw_needs_normalization = False
        self.set_ifbw_display_unit(ifbw_unit)

    def on_ifbw_changed(self, *args):
        if self._updating_ifbw_entry:
            return

        self._ifbw_needs_normalization = True
        value = self.ifbw_var.get().strip()
        if not value:
            self.set_ifbw_display_unit("Hz")
            return

        try:
            bandwidth_hz = float(value)
        except ValueError:
            return
        if not math.isfinite(bandwidth_hz) or bandwidth_hz <= 0:
            return

        _, unit = self.format_ifbw_for_entry(bandwidth_hz)
        self.set_ifbw_display_unit(unit)

    def normalize_ifbw_entry(self, event=None):
        if not self._ifbw_needs_normalization:
            return

        try:
            bandwidth_hz = float(self.ifbw_var.get().strip())
        except ValueError:
            return
        if not math.isfinite(bandwidth_hz) or bandwidth_hz <= 0:
            return

        display_value, unit = self.format_ifbw_for_entry(bandwidth_hz)
        self._updating_ifbw_entry = True
        try:
            self.ifbw_var.set(display_value)
        finally:
            self._updating_ifbw_entry = False
        self._ifbw_needs_normalization = False
        self.set_ifbw_display_unit(unit)

    def set_ifbw_display_unit(self, unit):
        self.ifbw_display_unit = unit
        self.L_Ifbw.configure(text=f"IFBW ({unit})")

    def report_command_error(self, error):
        self.log.text("VNA command failed: " + str(error))

    @staticmethod
    def format_frequency_for_entry(value):
        if value is None:
            return None

        value = str(value).strip()
        if not value:
            return None

        try:
            frequency_hz = float(value)
            frequency_ghz = frequency_hz / 1e9
            return ("%.9g" % frequency_ghz)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def format_query_value(value):
        if value is None:
            return None

        value = str(value).strip()
        if not value:
            return None

        try:
            number = float(value)
            if number.is_integer():
                return str(int(number))
            return ("%.9g" % number)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def format_ifbw_for_entry(bandwidth_hz):
        unit = "KHz" if bandwidth_hz >= 1000 else "Hz"
        display_value = bandwidth_hz / 1000 if unit == "KHz" else bandwidth_hz
        return VnaSetting.format_query_value(display_value), unit

    @staticmethod
    def format_ifbw_for_command(value, display_unit):
        try:
            bandwidth = float(value)
        except (TypeError, ValueError):
            return None

        if display_unit == "KHz":
            bandwidth *= 1000
        if not math.isfinite(bandwidth) or bandwidth <= 0:
            return None
        return VnaSetting.format_query_value(bandwidth)

    def select_band(self, band_option):
        from calstatus import calstatus

        if calstatus.check() and self.get_current_waveguide_band() != band_option.split()[0]:
            self.show_calibration_band_warning()
            return

        self.ddValue.set(band_option)

        for option, button in self.band_buttons.items():
            button.configure(
                bg=APP_COLORS["accent"] if option == band_option else APP_COLORS["control_bg"]
            )

    def show_calibration_band_warning(self):
        messagebox.showwarning(
            "Calibration Warning",
            "Warning: Changing the WG Band requires a PRESET. Current calibration will be "
            "invalid. PRESET the VNA, select the WG Band, and recalibrate.",
            parent=window,
        )

    def get_current_waveguide_band(self):
        start_frequency = connection.query_when_operation_ready("SENS1:FREQ:STAR?")
        stop_frequency = connection.query_when_operation_ready("SENS1:FREQ:STOP?")
        start_ghz = self.format_frequency_for_entry(start_frequency)
        stop_ghz = self.format_frequency_for_entry(stop_frequency)
        if start_ghz is None or stop_ghz is None:
            return None

        start_ghz = float(start_ghz)
        stop_ghz = float(stop_ghz)
        if (
            not math.isfinite(start_ghz)
            or not math.isfinite(stop_ghz)
            or start_ghz >= stop_ghz
        ):
            return None

        for band_option in self.ddOptions:
            match = re.search(r"\(([\d.]+)\s-\s([\d.]+)\)", band_option)
            if match is None:
                continue
            lower_limit, upper_limit = map(float, match.groups())
            if lower_limit <= start_ghz and stop_ghz <= upper_limit:
                return band_option.split()[0]
        return ""

    def ddListener(self, *args):
        selected = self.ddValue.get()
        if not selected:
            return

        for option, button in self.band_buttons.items():
            button.configure(
                bg=APP_COLORS["accent"] if option == selected else APP_COLORS["control_bg"]
            )
        self.setCutoffAndBand(selected)

    def setCutoffAndBand(self, fullband):
        if not fullband:
            return
        
        regex = re.compile(r"^(WR.+)\s\((?<=\()(.+)\s-\s(.+)(?=\))")
        result = re.search(regex, fullband)
        band = result[1]
        sample_holder_thickness_mm = {
            "WR187": "19.98",
            "WR137": "13.49",
            "WR90": "9.44",
            "WR62": "6.31",
            "WR42": "4.34",
        }[band]
        for material_tab in (nrw_ori, nrw_exp):
            material_tab.set_sample_holder_thickness(sample_holder_thickness_mm)
            material_tab.set_waveguide_frequency_limits(result[2], result[3])
        waveguide_cutoff = {
            "WR187": "3.155E9",
            "WR137": "4.285E9",
            "WR90": "6.56E9",
            "WR62": "9.49E9",
            "WR42": "14.08E9",
        }[band]
        cutoff = '6.557e9'
        if (band == 'WR187'):
            cutoff = '3.153e9'
        elif (band == 'WR137'):
            cutoff = '4.301e9'
        elif (band == 'WR90'):
            cutoff = '6.557e9'
        elif (band == 'WR62'):
            cutoff = '9.488e9'
        elif (band == 'WR42'):
            cutoff = '14.051e9'
        print(">>>>>>>>>>>", band, result[2], result[3], cutoff)
        setCutOffFreq(cutoff)
        self.E_StartFr.delete(0, tk.END)
        self.E_StartFr.insert(0, result[2])
        self.E_StopFr.delete(0, tk.END)
        self.E_StopFr.insert(0, result[3])
        commands = (
            ":SENS1:CORR:COLL:METH SSLT",
            ":SENS1:CORR:COLL:LINE WAVE",
            ":SENS1:CORR:COLL:WAV:LAB '" + band + "'",
            "SENS1:FREQ:STAR " + result[2] + "e9",
            "SENS1:FREQ:STOP " + result[3] + "e9",
            ":SENS1:CORR:COLL:WAV:FREQ " + waveguide_cutoff,
        )
        self.log.text("Configuring " + band + "...")
        run_command_exclusive_async(
            lambda: self.send_commands(commands),
            on_error=self.report_command_error,
        )

    @staticmethod
    def send_commands(commands):
        for command in commands:
            connection.send_when_operation_ready(command)

    def start(self):
        self.normalize_ifbw_entry()
        ifbw_command_value = self.format_ifbw_for_command(
            self.E_Ifbw.get(),
            self.ifbw_display_unit,
        )
        if ifbw_command_value is None:
            self.log.text("IFBW must be a positive numeric value.")
            return

        commands = (
            "SENS1:FREQ:STAR " + self.E_StartFr.get() + "E9",
            "SENS1:FREQ:STOP " + self.E_StopFr.get() + "E9",
            "SENS1:SWEep:POINt " + self.E_Dp.get(),
            "SENS1:BWID " + ifbw_command_value,
            "RTL",
        )
        self.log.text("Applying VNA settings...")

        def apply_settings():
            self.send_commands(commands)
            call_in_ui_thread(self.clear_band_selection)
            call_in_ui_thread(self.log.text, "Done!")

        run_command_exclusive_async(
            apply_settings,
            on_error=self.report_command_error,
        )

    def setBand(self, index):
        self.ddValue.set(self.ddOptions[index])

vnasetting = VnaSetting()