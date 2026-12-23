from skrf import Network
import numpy as np
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import skrf as rf
rf.stylely()
from window import frame_nrw_ori_exp, window, enableTabs
import tkinter as tk
from tkinter import font as tkfont
from connection import connection
import os
from tkinter import messagebox, ttk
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
    MAXIMIZED_GRAPH_POSITION,
    GraphAxesAnimator,
    GraphMarkerController,
    exportGraphDataAndScreenshot,
)
from two_layer_nrw import (
    estimate_two_layer_thicknesses_staged,
    retrieve_two_layer_permittivity_directions,
    retrieve_two_layer_properties_bidirectional,
)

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
        self.trace_names = ("Sample A", "Sample B")
        self.graph_type_options = ("ε′", "tan δ", "μᵣ")
        self.selected_trace = "Sample A"
        self.trace_graph_types = {
            trace: "ε′"
            for trace in self.trace_names
        }
        self.auto_thickness_var = tk.BooleanVar(value=False)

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

        mut_label = tk.Button(self.frame1, text="T-(MUT) mm", padx=1, width=8)
        mut_label.place(x=0, y=32, width=90, height=25)
        button_font = tkfont.nametofont(
            mut_label.cget("font"),
            root=self.frame1,
        ).actual()
        self.measurement_font = FontProperties(
            family=button_font["family"],
            size=abs(button_font["size"]),
            weight=button_font["weight"],
            style="italic" if button_font["slant"] == "italic" else "normal",
        )
        self.measurement_field_bbox = {
            "boxstyle": "round,pad=0.25",
            "facecolor": APP_COLORS["control_bg"],
            "edgecolor": APP_COLORS["border"],
            "linewidth": 0.8,
        }
        self.EO_Lcombined = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_Lcombined.place(x=95, y=32, width=60, height=25)

        self.auto_thickness_checkbutton = tk.Checkbutton(
            self.frame1,
            text="Auto thickness",
            variable=self.auto_thickness_var,
            command=self.on_auto_thickness_change,
        )
        self.auto_thickness_checkbutton.place(
            x=330,
            y=32,
            width=140,
            height=25,
        )
        sh_label = tk.Button(self.frame1, text="T-(SH) mm", padx=1, width=8)
        sh_label.place(x=165, y=32, width=90, height=25)

        self.EO_Ltotal = tk.Entry(self.frame1, width=6, justify="center")
        self.EO_Ltotal.place(x=260, y=32, width=60, height=25)
        self.EO_Ltotal.insert(0, '3')

        tk.Label(self.frame1, text="Trace:").place(
            x=175,
            y=0,
            width=40,
            height=25,
        )
        self.trace_dropdown = ttk.Combobox(
            self.frame1,
            values=self.trace_names,
            state="readonly",
            width=7,
        )
        self.trace_dropdown.set(self.selected_trace)
        self.trace_dropdown.place(x=215, y=0, width=80, height=25)
        self.trace_dropdown.bind("<<ComboboxSelected>>", self.on_trace_change)

        tk.Label(self.frame1, text="Graph Type").place(
            x=300,
            y=0,
            width=65,
            height=25,
        )
        self.graph_type_dropdown = ttk.Combobox(
            self.frame1,
            values=self.graph_type_options,
            state="readonly",
            width=7,
        )
        self.graph_type_dropdown.set(
            self.trace_graph_types[self.selected_trace]
        )
        self.graph_type_dropdown.place(x=365, y=0, width=90, height=25)
        self.graph_type_dropdown.bind(
            "<<ComboboxSelected>>",
            self.on_graph_type_change,
        )

        self.graph_epsilon_a = []
        self.graph_epsilon_b = []
        self.graph_loss_tangent_a = []
        self.graph_loss_tangent_b = []
        self.graph_frequency = []
        self.thickness_a_m = None
        self.thickness_b_m = None
        self.measurement_field_artists = [[None, None], [None, None]]


        # Matplotlib Figure
        # fig, ax = plt.subplots()
        figure = Figure(figsize=(7.0, 5.0), dpi=100)
        figure.clf()

        axes1 = figure.add_subplot(121); axes1.grid()
        axes2 = figure.add_subplot(122); axes2.grid()
        figure.subplots_adjust(
            left=0.08,
            right=0.92,
            bottom=0.16,
            top=0.9,
            wspace=0.3,
        )
        self.axes = (axes1, axes2)
        setGraphPalette(figure, self.axes)
        setBlackGraphBorders(self.axes)
        self.axes_positions = tuple(axis.get_position().frozen() for axis in self.axes)
        self.maximized_axis = None

        # Create Canvas
        canvas = FigureCanvasTkAgg(figure, master=frame_nrw_ori_exp)
        self.canvas = canvas
        self.update_measurement_titles()
        self.graph_animator = GraphAxesAnimator(
            self.canvas,
            self.axes,
            window.after,
            window.after_cancel,
        )
        self.marker_controller = GraphMarkerController(self.canvas, self.axes)
        self.set_axis_labels()
        self.highlight_selected_trace_boundary()
        canvas.get_tk_widget().pack(side='top', fill='both', expand=True, pady=(85, 0))
        canvas.mpl_connect('button_press_event', self.on_graph_click)
        canvas.mpl_connect('button_release_event', self.marker_controller.on_button_release)
        canvas.mpl_connect('motion_notify_event', self.marker_controller.on_motion)
        canvas.mpl_connect('key_press_event', self.on_graph_key)
        canvas.draw_idle()

    def update_measurement_titles(self):
        self.clear_measurement_field_artists()
        if self.thickness_a_m is None or self.thickness_b_m is None:
            value_a = "0.000 mm"
            value_b = "0.000 mm"
        else:
            value_a = f"{self.thickness_a_m * 1000:.3f} mm"
            value_b = f"{self.thickness_b_m * 1000:.3f} mm"
        for index, (axis, label, value, color) in enumerate(
            zip(
                self.axes[:2],
                ("Sample A (T)", "Sample B (T)"),
                (value_a, value_b),
                ("green", "blue"),
            )
        ):
            self.measurement_field_artists[index][0] = axis.text(
                0.02,
                1.0,
                label,
                transform=axis.transAxes,
                ha="left",
                va="baseline",
                color=APP_COLORS["text"],
                fontproperties=self.measurement_font,
                bbox=self.measurement_field_bbox,
            )
            self.measurement_field_artists[index][1] = axis.text(
                0.98,
                1.0,
                value,
                transform=axis.transAxes,
                ha="right",
                va="baseline",
                color=color,
                fontproperties=self.measurement_font,
                bbox=self.measurement_field_bbox,
            )

    def clear_measurement_field_artists(self):
        for field_artists in self.measurement_field_artists:
            for index, artist in enumerate(field_artists):
                if artist is not None:
                    artist.remove()
                    field_artists[index] = None

    def graph_data_for_trace(self, trace):
        trace_index = self.trace_names.index(trace)
        graph_type = self.trace_graph_types[trace]
        if graph_type == "ε′":
            values = (
                self.graph_epsilon_a
                if trace_index == 0
                else self.graph_epsilon_b
            )
            ylabel = (
                r"$\varepsilon'_{\mathrm{r,A}}$"
                if trace_index == 0
                else r"$\varepsilon'_{\mathrm{r,B}}$"
            )
            decimals = 2
        elif graph_type == "tan δ":
            values = (
                self.graph_loss_tangent_a
                if trace_index == 0
                else self.graph_loss_tangent_b
            )
            ylabel = (
                r"$\tan\delta_{\mathrm{A}}$"
                if trace_index == 0
                else r"$\tan\delta_{\mathrm{B}}$"
            )
            decimals = 4
        else:
            values = [1.0] * len(self.graph_frequency)
            ylabel = (
                r"$\mu_{\mathrm{r,A}}$"
                if trace_index == 0
                else r"$\mu_{\mathrm{r,B}}$"
            )
            decimals = 3
        return values, ylabel, decimals

    def set_axis_labels(self):
        for trace, axis in zip(self.trace_names, self.axes):
            _, ylabel, decimals = self.graph_data_for_trace(trace)
            axis.set(xlabel="Frequency (GHz)", ylabel=ylabel)
            axis.grid()
            setFrequencyAxisFormatter(axis, 1e9)
            setDecimalAxisFormatter(axis, decimals)
            self.marker_controller.set_axis_marker_formatter(
                axis,
                lambda x_value, y_value, axis=axis, decimals=decimals: (
                    f"X: {self.marker_controller.format_x_value(axis, x_value)}\n"
                    f"Y: {y_value:.{decimals}f}"
                ),
            )

    def on_trace_change(self, event):
        self.selected_trace = event.widget.get()
        self.graph_type_dropdown.set(
            self.trace_graph_types[self.selected_trace]
        )
        self.highlight_selected_trace_boundary()
        self.canvas.draw_idle()

    def on_graph_type_change(self, event):
        selected_axis = self.axes[self.trace_names.index(self.selected_trace)]
        self.trace_graph_types[self.selected_trace] = event.widget.get()
        self.marker_controller.clear_axis(selected_axis)
        if self.graph_frequency:
            self.render_graphs()
        else:
            self.set_axis_labels()
            self.canvas.draw_idle()

    def highlight_selected_trace_boundary(self):
        selected_axis = self.axes[self.trace_names.index(self.selected_trace)]
        for axis in self.axes:
            is_selected = axis is selected_axis
            border_color = (
                APP_COLORS["danger_text"] if is_selected else "black"
            )
            for spine in axis.spines.values():
                spine.set_color(border_color)
                spine.set_linewidth(2.0 if is_selected else 1.0)

    def select_trace_for_axis(self, axis):
        trace = self.trace_names[self.axes.index(axis)]
        if trace != self.selected_trace:
            self.selected_trace = trace
            self.trace_dropdown.set(trace)
            self.graph_type_dropdown.set(self.trace_graph_types[trace])
            self.highlight_selected_trace_boundary()

    def export_data(self):
        thickness_a_m = self.thickness_a_m
        thickness_b_m = self.thickness_b_m
        if (
            not self.graph_frequency
            or thickness_a_m is None
            or thickness_b_m is None
        ):
            messagebox.showwarning(
                "No measurement data",
                "Complete a material measurement before exporting data.",
                parent=window,
            )
            return

        rows = (
            (
                frequency,
                (thickness_a_m + thickness_b_m) * 1000,
                thickness_a_m * 1000,
                thickness_b_m * 1000,
                epsilon_a,
                epsilon_b,
                loss_tangent_a,
                loss_tangent_b,
            )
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
                "Combined material thickness (mm)",
                "Shared material A thickness (mm)",
                "Shared material B thickness (mm)",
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

    def clear_auto_thickness_result(self):
        if self.auto_thickness_var.get():
            self.EO_Lcombined.configure(state="normal")
            self.EO_Lcombined.delete(0, tk.END)
            self.EO_Lcombined.configure(state="disabled")

    def on_auto_thickness_change(self):
        if self.auto_thickness_var.get():
            self.EO_Lcombined.configure(state="normal")
            self.EO_Lcombined.delete(0, tk.END)
            self.thickness_a_m = None
            self.thickness_b_m = None
            self.update_measurement_titles()
            if self.graph_frequency and hasattr(self, "data"):
                try:
                    self.calculate_data()
                except (ValueError, RuntimeError) as error:
                    messagebox.showerror(
                        "Two-layer retrieval failed",
                        str(error),
                        parent=window,
                    )
                else:
                    self.render_graphs()
        self.update_geometry_control_states()

    def update_geometry_control_states(self):
        self.EO_Lcombined.configure(
            state=(
                "disabled"
                if self.running or self.auto_thickness_var.get()
                else "normal"
            )
        )
        self.EO_Ltotal.configure(
            state="disabled" if self.running else "normal"
        )
        self.auto_thickness_checkbutton.configure(
            state="disabled" if self.running else "normal"
        )

    def set_waveguide_frequency_limits(self, start_frequency_ghz, stop_frequency_ghz):
        self.waveguide_frequency_limits_hz = (
            float(start_frequency_ghz) * 1e9,
            float(stop_frequency_ghz) * 1e9,
        )

    def clear_waveguide_frequency_limits(self):
        self.waveguide_frequency_limits_hz = None

    def sample_geometry_m(self):
        try:
            holder_length_m = float(self.EO_Ltotal.get()) / 1000
            combined_thickness_m = (
                None
                if self.auto_thickness_var.get()
                else float(self.EO_Lcombined.get()) / 1000
            )
        except ValueError as error:
            raise ValueError(
                "Enter a numeric sample-holder length."
                if self.auto_thickness_var.get()
                else "Enter numeric values for the known combined thickness "
                "and holder length, or enable Auto thickness."
            ) from error

        if not np.isfinite(holder_length_m) or (
            combined_thickness_m is not None
            and not np.isfinite(combined_thickness_m)
        ):
            raise ValueError("Geometry values must be finite.")
        if combined_thickness_m is None:
            if holder_length_m <= 0:
                raise ValueError("Sample-holder length must be greater than zero.")
            return None, holder_length_m
        if combined_thickness_m <= 2e-6:
            raise ValueError(
                "Combined material thickness must exceed 0.002 mm for two layers."
            )
        if holder_length_m <= 0:
            raise ValueError("Holder length must be greater than zero.")
        if combined_thickness_m > holder_length_m:
            raise ValueError(
                "Combined material thickness cannot exceed the holder length."
            )
        return combined_thickness_m, holder_length_m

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
            self.update_geometry_control_states()
            enableTabs(True)
        else:
            try:
                self.sample_geometry_m()
            except ValueError as error:
                messagebox.showerror(
                    "Invalid sample geometry",
                    str(error),
                    parent=window,
                )
                return

            self.clear_auto_thickness_result()
            enableTabs([self.tab_index])
            self.counter = 0
            self.thickness_a_m = None
            self.thickness_b_m = None
            self.update_measurement_titles()
            self.canvas.draw_idle()
            self.running = True
            self.b1['text'] = 'Stop Meas.'
            self.b1.configure(
                bg=APP_COLORS["danger_bg"],
                fg=APP_COLORS["danger_text"],
            )
            self.update_geometry_control_states()
            self.frequency_limits_hz = (
                self.waveguide_frequency_limits_hz
                if self.waveguide_frequency_limits_hz is not None
                else getVnaFrequencyLimitsHz(connection)
            )
            self.store_file()

    def on_graph_click(self, event):
        if event.button == 1:
            for axis, field_artists in zip(
                self.axes,
                self.measurement_field_artists,
            ):
                if not axis.get_visible():
                    continue
                if (
                    self.maximized_axis is not None
                    and axis is not self.maximized_axis
                ):
                    continue
                if any(
                    artist is not None and artist.contains(event)[0]
                    for artist in field_artists
                ):
                    self.select_trace_for_axis(axis)
                    if event.dblclick:
                        self.toggle_graph_zoom(axis)
                    self.canvas.draw_idle()
                    return

        if event.inaxes not in self.axes:
            return

        if (
            self.maximized_axis is not None
            and event.inaxes is not self.maximized_axis
        ):
            return

        if event.dblclick:
            self.select_trace_for_axis(event.inaxes)
            self.toggle_graph_zoom(event.inaxes)
            self.canvas.draw_idle()
            return

        self.marker_controller.on_button_press(event)

    def on_graph_key(self, event):
        if event.key == "escape" and self.maximized_axis is not None:
            self.restore_graphs()

    def toggle_graph_zoom(self, axis):
        if self.maximized_axis is axis:
            self.restore_graphs()
        else:
            self.maximize_graph(axis)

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

        return self.render_graphs()

    def render_graphs(self):
        marker_positions = self.marker_controller.prepare_for_redraw()

        self.clear_measurement_field_artists()
        for axis in self.axes:
            axis.clear()
        self.set_axis_labels()
        self.update_measurement_titles()
        for trace, axis in zip(self.trace_names, self.axes):
            values, _, _ = self.graph_data_for_trace(trace)
            color = "green" if trace == "Sample A" else "blue"
            axis.plot(self.graph_frequency, values, color=color)
            finite_values = np.asarray(values, dtype=float)
            finite_values = finite_values[np.isfinite(finite_values)]
            if finite_values.size:
                axis.set_ylim(
                    float(np.min(finite_values)) - 0.1,
                    float(np.max(finite_values)) + 0.1,
                )
        setGraphPalette(self.canvas.figure, self.axes)

        if self.frequency_limits_hz is not None:
            for axis in self.axes:
                setVnaFrequencyAxis(axis, self.frequency_limits_hz, 1e9)

        setBlackGraphBorders(self.axes)
        self.highlight_selected_trace_boundary()
        self.marker_controller.restore_after_redraw(marker_positions)
        self.canvas.draw_idle()
        return True

    def calculate_data(self):
        combined_thickness_m, holder_length_m = self.sample_geometry_m()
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

        retrieval_arguments = (
            self.data.f,
            s11_values,
            s21_values,
            s12_values,
            s22_values,
            cutoff_frequency,
        )
        if combined_thickness_m is None:
            staged_estimates = estimate_two_layer_thicknesses_staged(
                *retrieval_arguments,
                holder_length_m,
                port_impedances[:, 0].real,
            )
            self.thickness_a_m, self.thickness_b_m = (
                staged_estimates["bidirectional"]
            )
            self.EO_Lcombined.configure(state="normal")
            self.EO_Lcombined.delete(0, tk.END)
            self.EO_Lcombined.insert(
                0,
                f"{(self.thickness_a_m + self.thickness_b_m) * 1000:.3f}",
            )
            self.EO_Lcombined.configure(state="disabled")
            forward_permittivities, reverse_permittivities = (
                retrieve_two_layer_permittivity_directions(
                    *retrieval_arguments,
                    self.thickness_a_m,
                    self.thickness_b_m,
                    holder_length_m,
                    port_impedances[:, 0].real,
                )
            )
        else:
            (
                self.thickness_a_m,
                self.thickness_b_m,
                forward_permittivities,
                reverse_permittivities,
            ) = retrieve_two_layer_properties_bidirectional(
                *retrieval_arguments,
                combined_thickness_m,
                holder_length_m,
                port_impedances[:, 0].real,
            )
        valid = (
            np.all(np.isfinite(forward_permittivities), axis=1)
            & np.all(np.isfinite(reverse_permittivities), axis=1)
        )
        if not np.any(valid):
            raise RuntimeError(
                "No valid two-layer permittivity values were retrieved."
            )

        forward = forward_permittivities[valid]
        reverse = reverse_permittivities[valid]
        epsilon_a = (forward[:, 0].real + reverse[:, 0].real) / 2
        epsilon_b = (forward[:, 1].real + reverse[:, 1].real) / 2
        loss_tangent_a = (
            -forward[:, 0].imag / forward[:, 0].real
            - reverse[:, 0].imag / reverse[:, 0].real
        ) / 2
        loss_tangent_b = (
            -forward[:, 1].imag / forward[:, 1].real
            - reverse[:, 1].imag / reverse[:, 1].real
        ) / 2
        self.graph_frequency = (self.data.f[valid] / 1e9).tolist()
        self.graph_epsilon_a = epsilon_a.real.tolist()
        self.graph_epsilon_b = epsilon_b.real.tolist()
        self.graph_loss_tangent_a = loss_tangent_a.tolist()
        self.graph_loss_tangent_b = loss_tangent_b.tolist()


nrw_exp = NRW_ORI_EXP()
