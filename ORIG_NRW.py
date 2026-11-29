from skrf import Network, constants
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import (FigureCanvasTkAgg, NavigationToolbar2Tk)
from matplotlib.backend_bases import MouseButton
import skrf as rf
rf.stylely()
from window import frame_nrw_ori, window, enableTabs
from tkinter import Button
import tkinter as tk
from pathlib import Path
import math
from connection import connection
import os
from tkinter import messagebox
from common import (
    APP_COLORS,
    defaultPauseTime,
    defaultWinUpdateTime,
    getCutOffFreq,
    getVnaFrequencyLimitsHz,
    setVnaFrequencyAxis,
    setBlackGraphBorders,
    setGraphPalette,
    setFourGraphLayout,
    MAXIMIZED_GRAPH_POSITION,
    GraphAxesAnimator,
    exportGraphDataAndScreenshot,
)
from scipy import signal

class NRW_ORI:
    MAX_MARKERS_PER_GRAPH = 2

    def __init__(self):

        dir_path = os.path.dirname(os.path.realpath(__file__))
        self.full_path = os.path.join(dir_path, 'NRW.s2p')

        self.counter = 0
        self.running = False
        self.update_pending = False
        self.pending_after_id = None
        self.frequency_limits_hz = None
        self.waveguide_frequency_limits_hz = None

        self.frame1 = tk.Frame(frame_nrw_ori)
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

        mut_label = tk.Button(self.frame1, text="T-(MUT) mm", padx=1, width=8)
        mut_label.place(x=0, y=32, width=90, height=25)

        self.EO_L = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_L.place(x=95, y=32, width=60, height=25)
        self.EO_L.insert(0, '2')

        sh_label = tk.Button(self.frame1, text="T-(SH) mm", padx=1, width=8)
        sh_label.place(x=165, y=32, width=90, height=25)

        self.EO_Ltotal = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_Ltotal.place(x=260, y=32, width=60, height=25)
        self.EO_Ltotal.insert(0, '3')

        self.graph_magnetic = []
        self.graph_electrical = []
        self.graph_magnetic_loss_tangent = []
        self.graph_electric_loss_tangent = []
        self.graph_frequency = []


        # Matplotlib Figure
        # fig, ax = plt.subplots()
        figure = Figure(figsize=(7.0, 5.0), dpi=100)
        figure.clf()

        global axes1
        global axes2
        global axes3
        global axes4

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
        self.graph_markers = {axis: [] for axis in self.axes}
        self.dragged_marker = None

        axes1.set(xlabel="Frequency (GHz)", ylabel=r"$\mu_{\mathrm{r}}$")
        axes2.set(xlabel="Frequency (GHz)", ylabel=r"$\varepsilon_{\mathrm{r}}$")
        axes3.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\mu}$")
        axes4.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\varepsilon}$")

        # Create Canvas
        global canvas
        canvas = FigureCanvasTkAgg(figure, master=frame_nrw_ori)
        self.canvas = canvas
        self.graph_animator = GraphAxesAnimator(
            self.canvas,
            self.axes,
            window.after,
            window.after_cancel,
        )
        canvas.get_tk_widget().pack(side='top', fill='both', expand=True, pady=(85, 0))
        canvas.mpl_connect('button_press_event', self.on_graph_click)
        canvas.mpl_connect('button_release_event', self.on_graph_release)
        canvas.mpl_connect('motion_notify_event', self.on_graph_motion)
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
            (frequency, magnetic, electrical, magnetic_loss, electric_loss)
            for frequency, magnetic, electrical, magnetic_loss, electric_loss in zip(
                self.graph_frequency,
                self.graph_magnetic,
                self.graph_electrical,
                self.graph_magnetic_loss_tangent,
                self.graph_electric_loss_tangent,
            )
        )
        exportGraphDataAndScreenshot(
            window,
            self.canvas.figure,
            "Export Material Measurement",
            (
                "Frequency (GHz)",
                "Relative permeability",
                "Relative permittivity",
                "Magnetic loss tangent",
                "Electric loss tangent",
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
            enableTabs(True)
        else:
            enableTabs([4])
            self.counter = 0
            self.running = True
            self.b1['text'] = 'Stop Meas.'
            self.b1.configure(
                bg=APP_COLORS["danger_bg"],
                fg=APP_COLORS["danger_text"],
            )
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

        if event.button == MouseButton.RIGHT:
            marker = self.find_graph_marker(event.inaxes, event)
            if marker is not None:
                marker["artist"].remove()
                marker["annotation"].remove()
                self.graph_markers[event.inaxes].remove(marker)
                if self.dragged_marker is not None and self.dragged_marker[1] is marker:
                    self.dragged_marker = None
                self.canvas.draw_idle()
            return

        if event.dblclick:
            if self.maximized_axis is event.inaxes:
                self.restore_graphs()
            else:
                self.maximize_graph(event.inaxes)
            return

        if (
            event.button != MouseButton.LEFT
            or event.xdata is None
            or not event.inaxes.lines
        ):
            return

        markers = self.graph_markers[event.inaxes]
        marker = self.find_graph_marker(event.inaxes, event)
        if marker is not None:
            self.dragged_marker = (event.inaxes, marker)
            return

        if len(markers) >= self.MAX_MARKERS_PER_GRAPH:
            return

        marker = self.draw_graph_marker(event.inaxes, event.xdata)
        if marker is not None:
            markers.append(marker)
            self.dragged_marker = (event.inaxes, marker)
        self.canvas.draw_idle()

    def find_graph_marker(self, axis, event):
        for marker in reversed(self.graph_markers[axis]):
            hits_marker, _ = marker["artist"].contains(event)
            hits_label, _ = marker["annotation"].contains(event)
            if hits_marker or hits_label:
                return marker
        return None

    def on_graph_release(self, event):
        if event.button == MouseButton.LEFT:
            self.dragged_marker = None

    def on_graph_motion(self, event):
        if self.dragged_marker is None:
            return

        axis, marker = self.dragged_marker
        if event.inaxes is not axis or event.xdata is None:
            return

        point = self.nearest_graph_point(axis, event.xdata)
        if point is None:
            return

        x_value, y_value = point
        marker["x"] = x_value
        marker["artist"].set_data([x_value], [y_value])
        marker["annotation"].xy = (x_value, y_value)
        marker["annotation"].set_text(
            f"X: {x_value:.6g} GHz\nY: {y_value:.6g}"
        )
        self.canvas.draw_idle()

    def draw_graph_marker(self, axis, target_x):
        point = self.nearest_graph_point(axis, target_x)
        if point is None:
            return None

        x_value, y_value = point
        marker, = axis.plot(
            [x_value],
            [y_value],
            marker="o",
            linestyle="none",
            color=APP_COLORS["danger_text"],
            markeredgecolor=APP_COLORS["surface"],
            markersize=6,
            picker=8,
            zorder=5,
        )
        annotation = axis.annotate(
            f"X: {x_value:.6g} GHz\nY: {y_value:.6g}",
            xy=(x_value, y_value),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=8,
            bbox={
                "boxstyle": "round,pad=0.25",
                "facecolor": APP_COLORS["panel_bg"],
                "edgecolor": APP_COLORS["border"],
                "alpha": 0.9,
            },
            zorder=6,
        )
        return {
            "x": x_value,
            "artist": marker,
            "annotation": annotation,
        }

    def nearest_graph_point(self, axis, target_x):
        lines = axis.get_lines()
        if not lines:
            return None

        x_values = np.asarray(lines[0].get_xdata(), dtype=float)
        y_values = np.asarray(lines[0].get_ydata(), dtype=float)
        valid_indices = np.flatnonzero(np.isfinite(x_values) & np.isfinite(y_values))
        if not valid_indices.size:
            return None

        index = valid_indices[np.argmin(np.abs(x_values[valid_indices] - target_x))]
        return float(x_values[index]), float(y_values[index])

    def restore_graph_markers(self, marker_positions):
        for axis, positions in marker_positions.items():
            for target_x in positions:
                marker = self.draw_graph_marker(axis, target_x)
                if marker is not None:
                    self.graph_markers[axis].append(marker)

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

        self.totalPoints = int(self.data.s.size / 4)
        marker_positions = {
            axis: [marker["x"] for marker in self.graph_markers[axis]]
            for axis in self.axes
        }
        self.dragged_marker = None

        # data.s11.plot_s_smith(ax=axes1, show_legend=True, label="s11")
        # data.s12.plot_s_db(ax=axes2, show_legend=True, label="s12")
        # data.s21.plot_s_db(ax=axes3, show_legend=True, label="s21")
        # data.s22.plot_s_smith(ax=axes4, show_legend=True, label="s22")

        # self.graph_magnetic.plot(ax=axes1, show_legend=True, label="s11")
        for axis in self.axes:
            axis.clear()
            self.graph_markers[axis] = []

        axes1.set(xlabel="Frequency (GHz)", ylabel=r"$\mu_{\mathrm{r}}$"); axes1.grid()
        axes2.set(xlabel="Frequency (GHz)", ylabel=r"$\varepsilon_{\mathrm{r}}$"); axes2.grid()
        axes3.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\mu}$"); axes3.grid()
        axes4.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\varepsilon}$"); axes4.grid()

        self.calculate_data()

        axes1.plot(self.graph_frequency, self.graph_magnetic, color="green")
        axes1.set(xlabel="Frequency (GHz)", ylabel=r"$\mu_{\mathrm{r}}$")

        axes2.plot(self.graph_frequency, self.graph_electrical, color="blue")
        axes2.set(xlabel="Frequency (GHz)", ylabel=r"$\varepsilon_{\mathrm{r}}$")

        axes3.plot(self.graph_frequency, self.graph_magnetic_loss_tangent, color="red")
        axes3.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\mu}$")

        axes4.plot(self.graph_frequency, self.graph_electric_loss_tangent, color="blue")
        axes4.set(xlabel="Frequency (GHz)", ylabel=r"$\tan\delta_{\varepsilon}$")
        setGraphPalette(self.canvas.figure, self.axes)

        if self.frequency_limits_hz is not None:
            for axis in (axes1, axes2, axes3, axes4):
                setVnaFrequencyAxis(axis, self.frequency_limits_hz, 1e9)

        setBlackGraphBorders(self.axes)
        self.restore_graph_markers(marker_positions)
        self.canvas.draw_idle()
        return True

    def calculate_data(self):
        self.graph_magnetic = []
        self.graph_electrical = []
        self.graph_magnetic_loss_tangent = []
        self.graph_electric_loss_tangent = []
        self.graph_frequency = []

        cutoff_frequency = float(getCutOffFreq())
        thickness = float(self.EO_L.get()) / 1000
        total_length = float(self.EO_Ltotal.get()) / 1000

        if thickness <= 0:
            print("ERROR: Material thickness must be greater than zero")
            return

        empty_length = 0.0
        air_length = total_length - thickness - empty_length
        if air_length < 0:
            print("ERROR: EO_Ltotal must be greater than or equal to EO_L")
            return

        speed_of_light = constants.c
        previous_gamma = None
        previous_log_inverse_t = None
        band_limits = self.waveguide_frequency_limits_hz

        for i in range(self.totalPoints):
            frequency = float(self.data.f[i])
            if frequency <= cutoff_frequency:
                continue
            if band_limits is not None and not band_limits[0] <= frequency <= band_limits[1]:
                continue

            wavelength = speed_of_light / frequency
            cutoff_wavelength = speed_of_light / cutoff_frequency
            yy = (1.0 / np.square(wavelength)) - (1.0 / np.square(cutoff_wavelength))
            if yy <= 0:
                continue

            gamma0 = 2.0 * np.pi * 1j * np.sqrt(yy)
            R1 = np.exp(-gamma0 * empty_length)
            R2 = np.exp(-gamma0 * air_length)

            s11 = self.data.s[i, 0, 0] / np.square(R1)
            s21 = self.data.s[i, 1, 0] / (R1 * R2)

            x = (np.square(s11) - np.square(s21) + 1.0) / (2.0 * s11)
            gamma_plus = x + np.sqrt(np.square(x) - 1.0)
            gamma_minus = x - np.sqrt(np.square(x) - 1.0)

            passive_candidates = [
                gamma for gamma in (gamma_plus, gamma_minus)
                if np.isfinite(gamma) and abs(gamma) <= 1.000001
            ]

            if passive_candidates:
                if previous_gamma is None:
                    gamma = min(passive_candidates, key=abs)
                else:
                    gamma = min(passive_candidates, key=lambda g: abs(g - previous_gamma))
            else:
                gamma = min((gamma_plus, gamma_minus), key=lambda g: abs(abs(g) - 1.0))

            previous_gamma = gamma

            transmission = (s11 + s21 - gamma) / (1.0 - (s11 + s21) * gamma)
            if not np.isfinite(transmission) or abs(transmission) < 1e-15:
                continue

            log_inverse_t = -np.log(transmission)
            if previous_log_inverse_t is not None:
                log_inverse_t = min(
                    (log_inverse_t + 2j * np.pi * n for n in range(-10, 11)),
                    key=lambda value: abs(value - previous_log_inverse_t)
                )
            previous_log_inverse_t = log_inverse_t

            inverse_wavelength_squared = -np.square(log_inverse_t / (2.0 * np.pi * thickness))
            reciprocal_phase_factor = np.sqrt(inverse_wavelength_squared)

            zeta = (1.0 + gamma) / (1.0 - gamma)
            mur = zeta * reciprocal_phase_factor / np.sqrt(yy)
            er = (np.square(wavelength) / mur) * (
                inverse_wavelength_squared + 1.0 / np.square(cutoff_wavelength)
            )

            if abs(mur) < 1e-15 or abs(er) < 1e-15:
                continue

            magnetic_loss_tangent = mur.imag / mur.real if abs(mur.real) > 1e-15 else np.nan
            electric_loss_tangent = er.imag / er.real if abs(er.real) > 1e-15 else np.nan

            self.graph_frequency.append(frequency / 1e9)
            self.graph_magnetic.append(mur.real)
            self.graph_electrical.append(er.real)
            self.graph_magnetic_loss_tangent.append(magnetic_loss_tangent)
            self.graph_electric_loss_tangent.append(electric_loss_tangent)


nrw_ori = NRW_ORI()
