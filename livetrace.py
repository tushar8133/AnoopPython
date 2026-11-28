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
from tkinter import Button, messagebox
from pathlib import Path
import os
import time
from common import (
    APP_COLORS,
    defaultPauseTime,
    defaultWinUpdateTime,
    getVnaFrequencyLimitsHz,
    setVnaFrequencyAxis,
    setBlackGraphBorders,
    setGraphPalette,
    setFourGraphLayout,
    MAXIMIZED_GRAPH_POSITION,
    GraphAxesAnimator,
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
        self.set_axis_labels()
        self.axes_positions = tuple(axis.get_position().frozen() for axis in self.axes)
        self.maximized_axis = None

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
        canvas.get_tk_widget().pack(side='top', fill='both', expand=True, pady=(85, 0))
        canvas.mpl_connect('draw_event', self.drawing_done)
        canvas.mpl_connect('button_press_event', self.on_graph_click)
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

    def on_graph_click(self, event):
        if event.inaxes not in self.axes:
            return

        if not event.dblclick:
            return

        if self.maximized_axis is event.inaxes:
            self.restore_graphs()
        else:
            self.maximize_graph(event.inaxes)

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
        self.set_axis_labels()

    def restore_graphs(self):
        target_positions = [position.bounds for position in self.axes_positions]
        self.maximized_axis = None
        self.graph_animator.transition(
            target_positions,
            (True for _ in self.axes),
        )
        self.set_axis_labels()

    def set_axis_labels(self):
        for axis in self.axes:
            axis.set_xlabel("Frequency (GHz)", labelpad=8)
            axis.set_ylabel("Magnitude (dB)", labelpad=8)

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

        self.data.frequency.unit = "GHz"

        for axis in self.axes:
            axis.clear()

        for axis in self.axes:
            axis.set(xlabel="Frequency (GHz)", ylabel="Magnitude (dB)")
        setGraphPalette(self.canvas.figure, self.axes)

        # path = Path(self.full_path)
        #data.s11.plot_s_db_time(ax=axes1, window='hamming', label="HTG")
        self.data.s11.plot_s_db(
            ax=axes1,
            show_legend=True,
            label=r"$S_{11}$",
            color="#E3B505",
            linewidth=0.9,
        )
        self.data.s12.plot_s_db(
            ax=axes2,
            show_legend=True,
            label=r"$S_{12}$",
            color="green",
            linewidth=0.9,
        )
        self.data.s21.plot_s_db(
            ax=axes3,
            show_legend=True,
            label=r"$S_{21}$",
            color="#00FFFF",
            linewidth=0.9,
        )
        self.data.s22.plot_s_db(
            ax=axes4,
            show_legend=True,
            label=r"$S_{22}$",
            color="#FF00FF",
            linewidth=0.9,
        )
        for axis in self.axes:
            axis.legend(loc="upper left")

        if self.frequency_limits_hz is not None:
            for axis in self.axes:
                setVnaFrequencyAxis(axis, self.frequency_limits_hz, 1)

        self.set_axis_labels()
        setBlackGraphBorders(self.axes)
        '''s11 = data.s11
        s11_w = data.windowed()
        s11_gated = data.s11.time_gate(center=2, span=4, t_unit='ns')

        # s11.plot_s_db_time()
        #s11_gated.plot_s_db_time(ax=axes1, window='rectangular', label="RTG")
        #s11_gated.plot_s_db_time(ax=axes1, window='hamming', label="HTG")
        s11_gated.plot_s_db_time(ax=axes1, label="TG")'''

        canvas.draw_idle()

livetrace = LiveTrace()
