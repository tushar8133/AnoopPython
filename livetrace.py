import matplotlib.pyplot as plt
import tkinter as tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import (FigureCanvasTkAgg, NavigationToolbar2Tk)
import numpy as np
from skrf import Network, Frequency
import skrf as rf
rf.stylely()
from window import frame_livetrace, window, enableTabs
from connection import connection
from tkinter import Button, messagebox, ttk
from matplotlib.patches import Circle, Rectangle
from pathlib import Path
import os
import time
from common import (
    APP_COLORS,
    defaultPauseTime,
    defaultWinUpdateTime,
    formatPlainDecimal,
    getVnaFrequencyLimitsHz,
    setFrequencyAxisFormatter,
    setPlainAxisFormatter,
    setVnaFrequencyAxis,
    setBlackGraphBorders,
    setGraphPalette,
    setFourGraphLayout,
    MAXIMIZED_GRAPH_POSITION,
    GraphAxesAnimator,
    GraphMarkerController,
    exportGraphDataAndScreenshot,
)

class LiveTrace:
    def __init__(self):

        dir_path = os.path.dirname(os.path.realpath(__file__))
        self.full_path = os.path.join(dir_path, 'livetrace.s2p')

        self.counter = 0
        self.running = False
        self.update_pending = False
        self.frequency_limits_hz = None
        self.trace_names = ("S11", "S12", "S21", "S22")
        self.graph_type_options = (
            "Log Mag",
            "Lin Mag",
            "Smith Chart",
            "VSWR",
            "Time domain",
        )
        self.selected_trace = "S11"
        self.trace_graph_types = {
            trace: "Log Mag"
            for trace in self.trace_names
        }

        self.b1 = Button(
            frame_livetrace,
            text="Start Trace",
            command=self.toggle,
            width=12,
            height=1,
        )
        self.b1.place(relx=0.0, rely=0.0, x=12, y=12, width=90, height=25, anchor="nw")
        self.export_button = Button(
            frame_livetrace,
            text="Export",
            command=self.export_data,
            width=10,
            height=1,
        )
        self.export_button.place(
            relx=0.0,
            rely=0.0,
            x=110,
            y=12,
            width=75,
            height=25,
            anchor="nw",
        )
        tk.Label(frame_livetrace, text="Trace:").place(
            relx=0.0,
            rely=0.0,
            x=195,
            y=12,
            width=40,
            height=25,
            anchor="nw",
        )
        self.trace_dropdown = ttk.Combobox(
            frame_livetrace,
            values=self.trace_names,
            state="readonly",
            width=6,
        )
        self.trace_dropdown.set(self.selected_trace)
        self.trace_dropdown.place(
            relx=0.0,
            rely=0.0,
            x=235,
            y=12,
            width=60,
            height=25,
            anchor="nw",
        )
        self.trace_dropdown.bind(
            "<<ComboboxSelected>>",
            self.on_trace_change,
        )
        self.graph_type_label = tk.Label(
            frame_livetrace,
            text="Graph Type",
        )
        self.graph_type_label.place(
            relx=0.0,
            rely=0.0,
            x=305,
            y=12,
            width=70,
            height=25,
            anchor="nw",
        )
        self.graph_type_dropdown = ttk.Combobox(
            frame_livetrace,
            values=self.graph_type_options,
            state="readonly",
            width=11,
        )
        self.graph_type_dropdown.set(self.trace_graph_types[self.selected_trace])
        self.graph_type_dropdown.place(
            relx=0.0,
            rely=0.0,
            x=380,
            y=12,
            width=100,
            height=25,
            anchor="nw",
        )
        self.graph_type_dropdown.bind(
            "<<ComboboxSelected>>",
            self.on_graph_type_change,
        )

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
        self.smith_boundary_frames = {}
        self.smith_boundary_backgrounds = {}

        # Create Canvas
        global canvas
        canvas = FigureCanvasTkAgg(figure, master=frame_livetrace)
        self.canvas = canvas
        self.graph_animator = GraphAxesAnimator(
            self.canvas,
            self.axes,
            window.after,
            window.after_cancel,
        )
        self.marker_controller = GraphMarkerController(
            self.canvas,
            self.axes,
            x_scale=1e-9,
        )
        self.set_axis_labels()
        self.highlight_selected_trace_boundary()
        canvas.get_tk_widget().pack(side='top', fill='both', expand=True, pady=(85, 0))
        canvas.mpl_connect('draw_event', self.drawing_done)
        canvas.mpl_connect('draw_event', self.update_smith_outer_boundaries)
        canvas.mpl_connect('button_press_event', self.on_graph_click)
        canvas.mpl_connect('button_release_event', self.marker_controller.on_button_release)
        canvas.mpl_connect('motion_notify_event', self.marker_controller.on_motion)
        canvas.mpl_connect('key_press_event', self.on_graph_key)
        canvas.draw_idle()

    def export_data(self):
        if not hasattr(self, "data"):
            messagebox.showwarning(
                "No measurement data",
                "Start a trace before exporting measurement data.",
                parent=window,
            )
            return

        s_db = self.data.s_db
        rows = (
            (
                float(frequency_hz / 1e9),
                float(s_db[index, 0, 0]),
                float(s_db[index, 0, 1]),
                float(s_db[index, 1, 0]),
                float(s_db[index, 1, 1]),
            )
            for index, frequency_hz in enumerate(self.data.f)
        )
        exportGraphDataAndScreenshot(
            window,
            self.canvas.figure,
            "Export Live Trace",
            (
                "Frequency (GHz)",
                "S11 Magnitude (dB)",
                "S12 Magnitude (dB)",
                "S21 Magnitude (dB)",
                "S22 Magnitude (dB)",
            ),
            rows,
        )

    def toggle(self):
        if self.running:
            self.running = False
            self.b1['text'] = 'Start Trace'
            self.b1.configure(
                bg=APP_COLORS["control_bg"],
                fg=APP_COLORS["text"],
            )
            enableTabs(True)
        else:
            enableTabs([3])
            self.counter = 0
            self.running = True
            self.b1['text'] = 'Stop Trace'
            self.b1.configure(
                bg=APP_COLORS["danger_bg"],
                fg=APP_COLORS["danger_text"],
            )
            self.frequency_limits_hz = getVnaFrequencyLimitsHz(connection)
            self.store_file()

    def drawing_done(self, x):
        if self.running and not self.update_pending and not self.graph_animator.active:
            self.update_pending = True
            window.after(defaultWinUpdateTime, self.store_file)

    def on_trace_change(self, event):
        self.selected_trace = event.widget.get()
        self.graph_type_dropdown.set(
            self.trace_graph_types[self.selected_trace]
        )
        self.highlight_selected_trace_boundary()
        self.canvas.draw_idle()

    def on_graph_type_change(self, event):
        selected_type = event.widget.get()
        previous_type = self.trace_graph_types[self.selected_trace]
        previous_domain = self.graph_x_domain(previous_type)
        selected_domain = self.graph_x_domain(selected_type)
        self.trace_graph_types[self.selected_trace] = selected_type
        selected_axis = self.axes[self.trace_names.index(self.selected_trace)]

        if previous_domain != selected_domain:
            self.marker_controller.clear_axis(selected_axis)

        if hasattr(self, "data"):
            self.render_graphs()
        else:
            self.set_axis_labels()

    def graph_x_domain(self, graph_type):
        if graph_type == "Smith Chart":
            return "smith"
        if graph_type == "Time domain":
            return "time"
        return "frequency"

    def highlight_selected_trace_boundary(self):
        selected_axis = self.axes[self.trace_names.index(self.selected_trace)]
        for trace, axis in zip(self.trace_names, self.axes):
            is_selected = axis is selected_axis
            boundary_color = (
                APP_COLORS["danger_text"] if is_selected else "black"
            )
            for spine in axis.spines.values():
                spine.set_color(boundary_color)
                spine.set_linewidth(2.0 if is_selected else 1.0)

            if self.trace_graph_types[trace] == "Smith Chart":
                for spine in axis.spines.values():
                    spine.set_visible(False)
                outer_boundary = next(
                    (
                        patch
                        for patch in axis.patches
                        if isinstance(patch, Circle)
                        and patch.get_clip_path() is None
                    ),
                    None,
                )
                if outer_boundary is not None:
                    outer_boundary.set_edgecolor(boundary_color)
                    outer_boundary.set_linewidth(2.0 if is_selected else 1.0)
                frame = self.smith_boundary_frames.get(axis)
                if frame is not None:
                    frame.set_edgecolor(boundary_color)
                    frame.set_linewidth(2.0 if is_selected else 1.0)

    def update_smith_outer_boundaries(self, _event=None):
        for trace, axis in zip(self.trace_names, self.axes):
            if self.trace_graph_types[trace] != "Smith Chart":
                continue

            frame = self.smith_boundary_frames.get(axis)
            if frame is None:
                background = Rectangle(
                    (0, 0),
                    1,
                    1,
                    facecolor=APP_COLORS["surface"],
                    edgecolor="none",
                    transform=axis.transAxes,
                    clip_on=False,
                    zorder=0,
                )
                axis.add_patch(background)
                self.smith_boundary_backgrounds[axis] = background
                frame = Rectangle(
                    (0, 0),
                    1,
                    1,
                    fill=False,
                    edgecolor=(
                        APP_COLORS["danger_text"]
                        if trace == self.selected_trace
                        else "black"
                    ),
                    linewidth=2.0 if trace == self.selected_trace else 1.0,
                    transform=axis.transAxes,
                    clip_on=False,
                    zorder=10,
                )
                axis.add_patch(frame)
                self.smith_boundary_frames[axis] = frame

            original = axis.get_position(original=True)
            active = axis.get_position()
            # Map the full subplot rectangle into the aspect-adjusted axes.
            bounds = (
                (original.x0 - active.x0) / active.width,
                (original.y0 - active.y0) / active.height,
                original.width / active.width,
                original.height / active.height,
            )
            current_bounds = (
                frame.get_x(),
                frame.get_y(),
                frame.get_width(),
                frame.get_height(),
            )
            if not np.allclose(current_bounds, bounds):
                frame.set_bounds(*bounds)
                self.smith_boundary_backgrounds[axis].set_bounds(*bounds)

    def graph_axis_at_event(self, event):
        if event.x is not None and event.y is not None:
            for axis in self.axes:
                if not axis.get_visible():
                    continue
                frame = self.smith_boundary_frames.get(axis)
                if frame is not None and frame.get_window_extent().contains(
                    event.x,
                    event.y,
                ):
                    return axis

        if event.inaxes in self.axes and event.inaxes.get_visible():
            return event.inaxes
        return None

    def select_trace_for_axis(self, axis):
        trace = self.trace_names[self.axes.index(axis)]
        if trace != self.selected_trace:
            self.selected_trace = trace
            self.trace_dropdown.set(trace)
            self.graph_type_dropdown.set(self.trace_graph_types[trace])
            self.highlight_selected_trace_boundary()

    def on_graph_click(self, event):
        axis = self.graph_axis_at_event(event)
        if axis is None:
            return

        if self.maximized_axis is not None and axis is not self.maximized_axis:
            return

        if event.dblclick:
            self.select_trace_for_axis(axis)
            if self.maximized_axis is axis:
                self.restore_graphs()
            else:
                self.maximize_graph(axis)
            return

        if event.inaxes is not axis:
            return
        self.marker_controller.on_button_press(event)

    def on_graph_key(self, event):
        if event.key == "escape" and self.maximized_axis is not None:
            self.restore_graphs()

    def maximize_graph(self, axis):
        self.maximized_axis = axis
        target_positions = [position.bounds for position in self.axes_positions]
        target_positions[self.axes.index(axis)] = MAXIMIZED_GRAPH_POSITION
        visible_axes = tuple(candidate is axis for candidate in self.axes)
        self.graph_animator.transition(target_positions, visible_axes)
        self.set_axis_labels()

    def restore_graphs(self):
        target_positions = [position.bounds for position in self.axes_positions]
        self.maximized_axis = None
        visible_axes = (True for _ in self.axes)
        self.graph_animator.transition(target_positions, visible_axes)
        self.set_axis_labels()

    def set_axis_labels(self):
        y_labels = {
            "Log Mag": "Magnitude (dB)",
            "Lin Mag": "Magnitude",
            "VSWR": "VSWR",
        }

        for trace, axis in zip(self.trace_names, self.axes):
            graph_type = self.trace_graph_types[trace]
            self.marker_controller.set_axis_marker_formatter(axis)

            if graph_type == "Smith Chart":
                axis.set_xlabel("")
                axis.set_ylabel("")
                setPlainAxisFormatter(axis)
                self.marker_controller.set_axis_x_format(axis, 1.0, "")
                self.marker_controller.set_axis_marker_formatter(
                    axis,
                    lambda real, imag, trace_name=trace: self.format_smith_marker(
                        trace_name,
                        real,
                        imag,
                    ),
                )
            elif graph_type == "Time domain":
                axis.set_xlabel("Time (ns)", labelpad=8)
                axis.set_ylabel("Magnitude (dB)", labelpad=8)
                setPlainAxisFormatter(axis)
                self.marker_controller.set_axis_x_format(axis, 1.0, "ns")
            else:
                axis.set_xlabel("Frequency (GHz)", labelpad=8)
                axis.set_ylabel(y_labels[graph_type], labelpad=8)
                setFrequencyAxisFormatter(axis, 1)
                self.marker_controller.set_axis_x_format(axis, 1e-9, "GHz")

    def format_smith_marker(self, trace_name, reflection_real, reflection_imag):
        network = getattr(self.data, trace_name.lower())
        reflection_coefficients = network.s[:, 0, 0]
        marker_reflection = complex(reflection_real, reflection_imag)
        index = int(np.argmin(np.abs(reflection_coefficients - marker_reflection)))
        reflection = reflection_coefficients[index]
        frequency_ghz = network.f[index] / 1e9

        if np.isclose(reflection, 1.0):
            return f"Freq: {formatPlainDecimal(frequency_ghz)} GHz\nZ: open circuit"

        reference_impedance = network.z0[index, 0]
        impedance = reference_impedance * (1 + reflection) / (1 - reflection)
        reactance_sign = "+" if impedance.imag >= 0 else "-"
        return (
            f"Freq: {formatPlainDecimal(frequency_ghz)} GHz\n"
            f"Z: {impedance.real:.4g} {reactance_sign} "
            f"j{abs(impedance.imag):.4g} Ω"
        )

    def plot_trace_graph(self, trace, axis):
        network = getattr(self.data, trace.lower())
        graph_type = self.trace_graph_types[trace]
        plot_method = {
            "Log Mag": network.plot_s_db,
            "Lin Mag": network.plot_s_mag,
            "Smith Chart": network.plot_s_smith,
            "VSWR": network.plot_s_vswr,
            "Time domain": network.plot_s_db_time,
        }[graph_type]
        color = {
            "S11": "#E3B505",
            "S12": "green",
            "S21": "#00FFFF",
            "S22": "#FF00FF",
        }[trace]
        plot_method(
            ax=axis,
            show_legend=True,
            label=f"${trace[0]}_{{{trace[1:]}}}$",
            color=color,
            linewidth=0.9,
        )
        if graph_type == "Smith Chart":
            axis.set_xlim(-1.1, 1.1)
            axis.set_ylim(-1.1, 1.1)
            axis.set_aspect("equal", adjustable="box")
            axis.apply_aspect()

    def store_file(self):
        if not self.running:
            self.update_pending = False
            return

        if os.path.isfile(self.full_path):
            os.remove(self.full_path)

        connection.send("MMEM:STOR '" + self.full_path + "'")
        window.after(int(defaultPauseTime * 1000), self.wait_for_file)

    def wait_for_file(self):
        if not self.running:
            self.update_pending = False
            return

        if os.path.isfile(self.full_path):
            self.update_pending = False
            print(">>>> file saved")
            self.plot_graphs()
        else:
            window.after(int(defaultPauseTime * 1000), self.wait_for_file)

    def plot_graphs(self):

        print('counter >>', self.counter)

        try:
            self.data = Network(self.full_path)
        except Exception as error:
            print("Problem in reading file:", error)
            self.update_pending = False
            if self.running:
                window.after(int(defaultPauseTime * 1000), self.store_file)
            return

        self.render_graphs()

    def render_graphs(self):
        self.data.frequency.unit = "GHz"
        marker_positions = self.marker_controller.prepare_for_redraw()

        for axis in self.axes:
            axis.clear()
        self.smith_boundary_frames.clear()
        self.smith_boundary_backgrounds.clear()

        for trace, axis in zip(self.trace_names, self.axes):
            if self.trace_graph_types[trace] != "Smith Chart":
                axis.set_aspect("auto")

        for axis in self.axes:
            axis.set(xlabel="Frequency (GHz)", ylabel="Magnitude (dB)")
        setGraphPalette(self.canvas.figure, self.axes)

        for trace, axis in zip(self.trace_names, self.axes):
            self.plot_trace_graph(trace, axis)
        for axis in self.axes:
            axis.legend(loc="upper left")

        if self.frequency_limits_hz is not None:
            for trace, axis in zip(self.trace_names, self.axes):
                if self.graph_x_domain(self.trace_graph_types[trace]) == "frequency":
                    setVnaFrequencyAxis(axis, self.frequency_limits_hz, 1)

        self.set_axis_labels()
        setBlackGraphBorders(self.axes)
        self.update_smith_outer_boundaries()
        self.highlight_selected_trace_boundary()
        self.marker_controller.restore_after_redraw(marker_positions)
        '''s11 = data.s11
        s11_w = data.windowed()
        s11_gated = data.s11.time_gate(center=2, span=4, t_unit='ns')

        # s11.plot_s_db_time()
        #s11_gated.plot_s_db_time(ax=axes1, window='rectangular', label="RTG")
        #s11_gated.plot_s_db_time(ax=axes1, window='hamming', label="HTG")
        s11_gated.plot_s_db_time(ax=axes1, label="TG")'''

        canvas.draw_idle()

livetrace = LiveTrace()
