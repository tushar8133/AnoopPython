from skrf import Network
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import skrf as rf
rf.stylely()
from window import frame_nrw_ori_exp, window, enableTabs
import tkinter as tk
from connection import connection
import os
from tkinter import messagebox
from common import (
    APP_COLORS,
    defaultPauseTime,
    defaultWinUpdateTime,
    getCutOffFreq,
    getVnaFrequencyLimitsHz,
    setFrequencyAxisFormatter,
    setDecimalAxisFormatter,
    setVnaFrequencyAxis,
    setBlackGraphBorders,
    setGraphPalette,
    setFourGraphLayout,
    MAXIMIZED_GRAPH_POSITION,
    GraphAxesAnimator,
    GraphMarkerController,
    exportGraphDataAndScreenshot,
)
from two_layer_nrw import retrieve_two_layer_permittivity_bidirectional

class NRW_ORI_EXP:
    def __init__(self):

        dir_path = os.path.dirname(os.path.realpath(__file__))
        self.full_path = os.path.join(dir_path, "WaveMAT_Exp.s2p")
        self.tab_index = 5

        self.counter = 0
        self.running = False
        self.update_pending = False
        self.pending_after_id = None
        self.frequency_limits_hz = None
        self.waveguide_frequency_limits_hz = None

        self.frame1 = tk.Frame(frame_nrw_ori_exp)
        self.frame1.place(relx=0.0, rely=0.0, x=12, y=12, width=520, height=70, anchor="nw")

        self.b1 = tk.Button(
            self.frame1,
            text="Start Meas.",
            command=self.toggle,
            width=12,
            height=1,
        )
        self.b1.place(x=0, y=0, width=90, height=25)

        self.export_button = tk.Button(
            self.frame1,
            text="Export",
            command=self.export_data,
            width=10,
            height=1,
        )
        self.export_button.place(x=95, y=0, width=75, height=25)

        tk.Label(self.frame1, text="Sample A (mm)").place(
            x=0,
            y=32,
            width=75,
            height=25,
        )
        self.EO_LA = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_LA.place(x=77, y=32, width=55, height=25)

        tk.Label(self.frame1, text="Sample B (mm)").place(
            x=140,
            y=32,
            width=75,
            height=25,
        )
        self.EO_LB = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_LB.place(x=217, y=32, width=55, height=25)

        tk.Label(self.frame1, text="Holder (mm)").place(
            x=280,
            y=32,
            width=90,
            height=25,
        )

        self.EO_Ltotal = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_Ltotal.place(x=372, y=32, width=60, height=25)
        self.EO_Ltotal.insert(0, '3')

        tk.Label(
            self.frame1,
            text="Port 1 and Port 2 directions averaged",
            anchor="w",
        ).place(x=180, y=0, width=330, height=25)

        self.graph_epsilon_a = []
        self.graph_epsilon_b = []
        self.graph_loss_tangent_a = []
        self.graph_loss_tangent_b = []
        self.graph_frequency = []


        # Matplotlib Figure
        # fig, ax = plt.subplots()
        figure = Figure(figsize=(7.0, 5.0), dpi=100)
        figure.clf()

        axes1 = figure.add_subplot(221); axes1.grid()
        axes2 = figure.add_subplot(222); axes2.grid()
        axes3 = figure.add_subplot(223); axes3.grid()
        axes4 = figure.add_subplot(224); axes4.grid()
        setFourGraphLayout(figure)
        self.axes = (axes1, axes2, axes3, axes4)
        setGraphPalette(figure, self.axes)
        setBlackGraphBorders(self.axes)
        self.axes_positions = tuple(axis.get_position().frozen() for axis in self.axes)
        self.maximized_axis = None

        y_labels = (
            r"$\varepsilon'_{\mathrm{r,A}}$",
            r"$\varepsilon'_{\mathrm{r,B}}$",
            r"$\tan\delta_{\mathrm{A}}$",
            r"$\tan\delta_{\mathrm{B}}$",
        )
        for axis, ylabel in zip(self.axes, y_labels):
            axis.set(xlabel="Frequency (GHz)", ylabel=ylabel)
            setFrequencyAxisFormatter(axis, 1e9)
            setDecimalAxisFormatter(axis)

        # Create Canvas
        canvas = FigureCanvasTkAgg(figure, master=frame_nrw_ori_exp)
        self.canvas = canvas
        self.graph_animator = GraphAxesAnimator(
            self.canvas,
            self.axes,
            window.after,
            window.after_cancel,
        )
        self.marker_controller = GraphMarkerController(self.canvas, self.axes)
        for index, axis in enumerate(self.axes):
            self.marker_controller.set_axis_marker_formatter(
                axis,
                lambda x_value, y_value, axis=axis, decimals=3 if index >= 2 else 2: (
                    f"X: {self.marker_controller.format_x_value(axis, x_value)}\n"
                    f"Y: {y_value:.{decimals}f}"
                ),
            )
        canvas.get_tk_widget().pack(side='top', fill='both', expand=True, pady=(85, 0))
        canvas.mpl_connect('button_press_event', self.on_graph_click)
        canvas.mpl_connect('button_release_event', self.marker_controller.on_button_release)
        canvas.mpl_connect('motion_notify_event', self.marker_controller.on_motion)
        canvas.mpl_connect('key_press_event', self.on_graph_key)
        canvas.draw_idle()

    def export_data(self):
        if not self.graph_frequency:
            messagebox.showwarning(
                "No measurement data",
                "Complete a material measurement before exporting data.",
                parent=window,
            )
            return

        rows = (
            (frequency, epsilon_a, epsilon_b, loss_tangent_a, loss_tangent_b)
            for frequency, epsilon_a, epsilon_b, loss_tangent_a, loss_tangent_b in zip(
                self.graph_frequency,
                self.graph_epsilon_a,
                self.graph_epsilon_b,
                self.graph_loss_tangent_a,
                self.graph_loss_tangent_b,
            )
        )
        exportGraphDataAndScreenshot(
            window,
            self.canvas.figure,
            "Export Material Measurement",
            (
                "Frequency (GHz)",
                "Average relative permittivity A",
                "Average relative permittivity B",
                "Average loss tangent A",
                "Average loss tangent B",
            ),
            rows,
        )

    def set_sample_holder_thickness(self, thickness_mm):
        self.EO_Ltotal.delete(0, tk.END)
        self.EO_Ltotal.insert(0, thickness_mm)

    def set_waveguide_frequency_limits(self, start_frequency_ghz, stop_frequency_ghz):
        self.waveguide_frequency_limits_hz = (
            float(start_frequency_ghz) * 1e9,
            float(stop_frequency_ghz) * 1e9,
        )

    def clear_waveguide_frequency_limits(self):
        self.waveguide_frequency_limits_hz = None

    def sample_thicknesses_m(self):
        try:
            thickness_a_m = float(self.EO_LA.get()) / 1000
            thickness_b_m = float(self.EO_LB.get()) / 1000
            holder_length_m = float(self.EO_Ltotal.get()) / 1000
        except ValueError as error:
            raise ValueError(
                "Enter numeric thicknesses for Sample A, Sample B, and the holder."
            ) from error

        if not np.all(
            np.isfinite((thickness_a_m, thickness_b_m, holder_length_m))
        ):
            raise ValueError("Thickness values must be finite.")
        if thickness_a_m <= 0 or thickness_b_m <= 0:
            raise ValueError("Both sample thicknesses must be greater than zero.")
        if holder_length_m <= 0:
            raise ValueError("Holder length must be greater than zero.")
        if thickness_a_m + thickness_b_m > holder_length_m:
            raise ValueError(
                "The combined sample thickness cannot exceed the holder length."
            )
        return thickness_a_m, thickness_b_m, holder_length_m

    def toggle(self):
        if self.running:
            self.running = False
            if self.pending_after_id is not None:
                window.after_cancel(self.pending_after_id)
                self.pending_after_id = None
            self.update_pending = False
            self.b1['text'] = 'Start Meas.'
            self.b1.configure(
                bg=APP_COLORS["control_bg"],
                fg=APP_COLORS["text"],
            )
            for entry in (self.EO_LA, self.EO_LB, self.EO_Ltotal):
                entry.configure(state="normal")
            enableTabs(True)
        else:
            try:
                self.sample_thicknesses_m()
            except ValueError as error:
                messagebox.showerror(
                    "Invalid sample thickness",
                    str(error),
                    parent=window,
                )
                return

            enableTabs([self.tab_index])
            self.counter = 0
            self.running = True
            self.b1['text'] = 'Stop Meas.'
            self.b1.configure(
                bg=APP_COLORS["danger_bg"],
                fg=APP_COLORS["danger_text"],
            )
            for entry in (self.EO_LA, self.EO_LB, self.EO_Ltotal):
                entry.configure(state="disabled")
            self.frequency_limits_hz = (
                self.waveguide_frequency_limits_hz
                if self.waveguide_frequency_limits_hz is not None
                else getVnaFrequencyLimitsHz(connection)
            )
            self.store_file()

    def on_graph_click(self, event):
        if event.inaxes not in self.axes:
            return

        if self.maximized_axis is not None and event.inaxes is not self.maximized_axis:
            return

        if event.dblclick:
            if self.maximized_axis is event.inaxes:
                self.restore_graphs()
            else:
                self.maximize_graph(event.inaxes)
            return

        self.marker_controller.on_button_press(event)

    def on_graph_key(self, event):
        if event.key == "escape" and self.maximized_axis is not None:
            self.restore_graphs()

    def maximize_graph(self, axis):
        self.maximized_axis = axis
        target_positions = [position.bounds for position in self.axes_positions]
        target_positions[self.axes.index(axis)] = MAXIMIZED_GRAPH_POSITION
        self.graph_animator.transition(
            target_positions,
            (candidate is axis for candidate in self.axes),
        )

    def restore_graphs(self):
        target_positions = [position.bounds for position in self.axes_positions]
        self.maximized_axis = None
        self.graph_animator.transition(
            target_positions,
            (True for _ in self.axes),
        )

    def store_file(self):
        self.pending_after_id = None
        if not self.running or self.update_pending:
            return

        self.update_pending = True
        if os.path.isfile(self.full_path):
            try:
                os.remove(self.full_path)
            except PermissionError as error:
                self.update_pending = False
                print("NRW output file is still in use; retrying:", error)
                self.pending_after_id = window.after(
                    int(defaultPauseTime * 1000),
                    self.store_file,
                )
                return
        connection.send("MMEM:STOR '" + self.full_path + "'")
        self.pending_after_id = window.after(
            int(defaultPauseTime * 1000),
            self.wait_for_file,
        )

    def wait_for_file(self):
        self.pending_after_id = None
        if not self.running:
            self.update_pending = False
            return

        if not os.path.isfile(self.full_path):
            self.pending_after_id = window.after(
                int(defaultPauseTime * 1000),
                self.wait_for_file,
            )
            return

        print(">>>> file saved ")
        self.counter += 1
        self.update_pending = False
        if not self.plot_graphs():
            self.pending_after_id = window.after(
                int(defaultPauseTime * 1000),
                self.wait_for_file,
            )
            return

        if self.running:
            self.pending_after_id = window.after(defaultWinUpdateTime, self.store_file)

    def plot_graphs(self):

        print('counter >>', self.counter)
        # path = Path("C:/test.s2p")

        try:
            self.data = Network(self.full_path)
        except PermissionError as error:
            print("NRW output file is still in use; retrying read:", error)
            return False
        except Exception as error:
            print("Problem in reading file:", error)
            return True

        try:
            self.calculate_data()
        except (ValueError, RuntimeError) as error:
            messagebox.showerror(
                "Two-layer retrieval failed",
                str(error),
                parent=window,
            )
            if self.running:
                self.toggle()
            return False

        marker_positions = self.marker_controller.prepare_for_redraw()

        # self.graph_magnetic.plot(ax=self.axes[0], show_legend=True, label="s11")
        for index, axis in enumerate(self.axes):
            axis.clear()
            setFrequencyAxisFormatter(axis, 1e9)
            setDecimalAxisFormatter(axis, 3 if index >= 2 else 2)

        y_labels = (
            r"$\varepsilon'_{\mathrm{r,A}}$",
            r"$\varepsilon'_{\mathrm{r,B}}$",
            r"$\tan\delta_{\mathrm{A}}$",
            r"$\tan\delta_{\mathrm{B}}$",
        )
        for axis, ylabel in zip(self.axes, y_labels):
            axis.set(xlabel="Frequency (GHz)", ylabel=ylabel)
            axis.grid()

        self.axes[0].plot(self.graph_frequency, self.graph_epsilon_a, color="green")

        self.axes[1].plot(self.graph_frequency, self.graph_epsilon_b, color="blue")

        self.axes[2].plot(
            self.graph_frequency,
            self.graph_loss_tangent_a,
            color="red",
        )

        self.axes[3].plot(
            self.graph_frequency,
            self.graph_loss_tangent_b,
            color="blue",
        )
        setGraphPalette(self.canvas.figure, self.axes)

        if self.frequency_limits_hz is not None:
            for axis in self.axes:
                setVnaFrequencyAxis(axis, self.frequency_limits_hz, 1e9)

        setBlackGraphBorders(self.axes)
        self.marker_controller.restore_after_redraw(marker_positions)
        self.canvas.draw_idle()
        return True

    def calculate_data(self):
        thickness_a_m, thickness_b_m, holder_length_m = self.sample_thicknesses_m()
        cutoff_frequency = float(getCutOffFreq())
        s11_values = self.data.s[:, 0, 0].copy()
        s21_values = self.data.s[:, 1, 0].copy()
        s12_values = self.data.s[:, 0, 1].copy()
        s22_values = self.data.s[:, 1, 1].copy()
        port_impedances = self.data.z0
        if not np.allclose(port_impedances[:, 0], port_impedances[:, 1]):
            raise ValueError("Both S-parameter ports must have matching impedances.")
        if not np.allclose(port_impedances[:, 0].imag, 0):
            raise ValueError("Complex S-parameter reference impedances are unsupported.")
        if self.waveguide_frequency_limits_hz is not None:
            start_frequency, stop_frequency = self.waveguide_frequency_limits_hz
            outside_band = (
                (self.data.f < start_frequency)
                | (self.data.f > stop_frequency)
            )
            s11_values[outside_band] = np.nan + 1j * np.nan
            s21_values[outside_band] = np.nan + 1j * np.nan
            s12_values[outside_band] = np.nan + 1j * np.nan
            s22_values[outside_band] = np.nan + 1j * np.nan

        permittivities = retrieve_two_layer_permittivity_bidirectional(
            self.data.f,
            s11_values,
            s21_values,
            s12_values,
            s22_values,
            cutoff_frequency,
            thickness_a_m,
            thickness_b_m,
            holder_length_m,
            port_impedances[:, 0].real,
        )
        valid = np.all(np.isfinite(permittivities), axis=1)
        if not np.any(valid):
            raise RuntimeError(
                "No valid two-layer permittivity values were retrieved."
            )

        epsilon_a = permittivities[valid, 0]
        epsilon_b = permittivities[valid, 1]
        self.graph_frequency = (self.data.f[valid] / 1e9).tolist()
        self.graph_epsilon_a = epsilon_a.real.tolist()
        self.graph_epsilon_b = epsilon_b.real.tolist()
        self.graph_loss_tangent_a = (-epsilon_a.imag / epsilon_a.real).tolist()
        self.graph_loss_tangent_b = (-epsilon_b.imag / epsilon_b.real).tolist()


nrw_exp = NRW_ORI_EXP()
