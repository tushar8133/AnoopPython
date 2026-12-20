
import csv
import math
from pathlib import Path
from tkinter import filedialog, messagebox
from matplotlib.backend_bases import MouseButton
from matplotlib.ticker import FuncFormatter
import numpy as np


APP_COLORS = {
    "app_bg": "#F4F7F5",
    "panel_bg": "#EDF3EF",
    "surface": "#FFFFFF",
    "control_bg": "#E5ECE7",
    "control_active": "#D6E8DC",
    "preset_bg": "#819DF9",
    "accent": "#B8FFD7",
    "accent_hover": "#E7F8EF",
    "border": "#C2CEC6",
    "border_strong": "#708077",
    "text": "#24332A",
    "danger_bg": "#FCE4E4",
    "danger_text": "#8F2D2D",
    "plot_grid": "#DCE4DE",
}

MAXIMIZED_GRAPH_POSITION = (0.12, 0.16, 0.76, 0.77)


defaultPauseTime = 0.5
defaultWinUpdateTime = 10

cutOffFreq = '6.557e9'

def setCutOffFreq(x):
    global cutOffFreq
    cutOffFreq = x

def getCutOffFreq():
    return cutOffFreq


def getVnaFrequencyLimitsHz(vna_connection):
    frequencies = []
    for query in ("SENS1:FREQ:STAR?", "SENS1:FREQ:STOP?"):
        vna_connection.send(query)
        response = vna_connection.receive(False)
        if response is None:
            print("Unable to read VNA frequency limits; graph limits will use trace data.")
            return None

        try:
            frequency = float(response)
        except (TypeError, ValueError):
            print(f"Invalid VNA frequency response for {query}: {response!r}")
            return None

        if not math.isfinite(frequency) or frequency < 0:
            print(f"Invalid VNA frequency response for {query}: {response!r}")
            return None
        frequencies.append(frequency)

    start_frequency, stop_frequency = frequencies
    if start_frequency >= stop_frequency:
        print("VNA start frequency must be less than its stop frequency; graph limits will use trace data.")
        return None

    return start_frequency, stop_frequency


def formatPlainDecimal(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def setPlainAxisFormatter(axis, scale=1.0):
    axis.xaxis.set_major_formatter(
        FuncFormatter(
            lambda value, _: formatPlainDecimal(value * scale)
        )
    )


def setDecimalAxisFormatter(axis, decimals=2):
    axis.yaxis.set_major_formatter(
        FuncFormatter(lambda value, _: f"{value:.{decimals}f}")
    )


def setFrequencyAxisFormatter(axis, axis_unit_hz):
    setPlainAxisFormatter(axis, axis_unit_hz / 1e9)


def setVnaFrequencyAxis(axis, frequency_limits_hz, axis_unit_hz):
    start_frequency_hz, stop_frequency_hz = frequency_limits_hz
    start = start_frequency_hz / axis_unit_hz
    stop = stop_frequency_hz / axis_unit_hz
    tick_count = 6
    ticks = [
        start + (stop - start) * index / (tick_count - 1)
        for index in range(tick_count)
    ]

    axis.set_xlim(start, stop)
    axis.set_xticks(ticks)
    setFrequencyAxisFormatter(axis, axis_unit_hz)


def setBlackGraphBorders(axes):
    for axis in axes:
        for spine in axis.spines.values():
            spine.set_visible(True)
            spine.set_color("black")


def setGraphPalette(figure, axes):
    figure.set_facecolor(APP_COLORS["app_bg"])
    for axis in axes:
        axis.set_facecolor(APP_COLORS["surface"])
        axis.grid(True, color=APP_COLORS["plot_grid"], linewidth=0.7)
        axis.tick_params(colors=APP_COLORS["text"])
        axis.xaxis.label.set_color(APP_COLORS["text"])
        axis.yaxis.label.set_color(APP_COLORS["text"])


def setFourGraphLayout(figure):
    figure.subplots_adjust(
        left=0.14,
        right=0.86,
        bottom=0.16,
        top=0.94,
        wspace=0.35,
        hspace=0.48,
    )


class GraphMarkerController:
    def __init__(
        self,
        canvas,
        axes,
        max_markers_per_graph=2,
        x_scale=1.0,
        x_unit="GHz",
    ):
        self.canvas = canvas
        self.axes = tuple(axes)
        self.max_markers_per_graph = max_markers_per_graph
        self.axis_x_formats = {
            axis: (x_scale, x_unit)
            for axis in self.axes
        }
        self.axis_marker_formatters = {}
        self.markers = {axis: [] for axis in self.axes}
        self.dragged_marker = None

    def set_axis_x_format(self, axis, scale, unit):
        self.axis_x_formats[axis] = (scale, unit)

    def set_axis_marker_formatter(self, axis, formatter=None):
        if formatter is None:
            self.axis_marker_formatters.pop(axis, None)
        else:
            self.axis_marker_formatters[axis] = formatter

    def format_x_value(self, axis, value):
        scale, unit = self.axis_x_formats[axis]
        formatted_value = formatPlainDecimal(value * scale)
        return f"{formatted_value} {unit}".rstrip()

    def format_marker_text(self, axis, x_value, y_value):
        formatter = self.axis_marker_formatters.get(axis)
        if formatter is not None:
            return formatter(x_value, y_value)
        return (
            f"X: {self.format_x_value(axis, x_value)}\n"
            f"Y: {y_value:.6g}"
        )

    def clear_axis(self, axis):
        for marker in self.markers[axis]:
            marker["artist"].remove()
            marker["annotation"].remove()
        self.markers[axis] = []
        if self.dragged_marker is not None and self.dragged_marker[0] is axis:
            self.dragged_marker = None

    def on_button_press(self, event):
        axis = event.inaxes
        if axis not in self.axes:
            return

        if event.button == MouseButton.RIGHT:
            marker = self.find_marker(axis, event)
            if marker is not None:
                marker["artist"].remove()
                marker["annotation"].remove()
                self.markers[axis].remove(marker)
                if self.dragged_marker is not None and self.dragged_marker[1] is marker:
                    self.dragged_marker = None
                self.canvas.draw_idle()
            return

        if (
            event.button != MouseButton.LEFT
            or event.xdata is None
            or not axis.lines
        ):
            return

        markers = self.markers[axis]
        marker = self.find_marker(axis, event)
        if marker is not None:
            self.dragged_marker = (axis, marker)
            return

        if len(markers) >= self.max_markers_per_graph:
            return

        marker = self.draw_marker(axis, event.xdata)
        if marker is not None:
            markers.append(marker)
            self.dragged_marker = (axis, marker)
            self.canvas.draw_idle()

    def find_marker(self, axis, event):
        for marker in reversed(self.markers[axis]):
            hits_marker, _ = marker["artist"].contains(event)
            hits_label, _ = marker["annotation"].contains(event)
            if hits_marker or hits_label:
                return marker
        return None

    def on_button_release(self, event):
        if event.button == MouseButton.LEFT:
            self.dragged_marker = None

    def on_motion(self, event):
        if self.dragged_marker is None:
            return

        axis, marker = self.dragged_marker
        if event.inaxes is not axis or event.xdata is None:
            return

        point = self.nearest_point(axis, event.xdata)
        if point is None:
            return

        x_value, y_value = point
        marker["x"] = x_value
        marker["artist"].set_data([x_value], [y_value])
        marker["annotation"].xy = (x_value, y_value)
        marker["annotation"].set_text(self.format_marker_text(axis, x_value, y_value))
        self.canvas.draw_idle()

    def draw_marker(self, axis, target_x):
        point = self.nearest_point(axis, target_x)
        if point is None:
            return None

        x_value, y_value = point
        artist, = axis.plot(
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
            self.format_marker_text(axis, x_value, y_value),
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
        return {"x": x_value, "artist": artist, "annotation": annotation}

    def nearest_point(self, axis, target_x):
        lines = axis.get_lines()
        if not lines:
            return None

        trace = next(
            (line for line in lines if not line.get_label().startswith("_")),
            lines[0],
        )
        x_values = np.asarray(trace.get_xdata(), dtype=float)
        y_values = np.asarray(trace.get_ydata(), dtype=float)
        valid_indices = np.flatnonzero(np.isfinite(x_values) & np.isfinite(y_values))
        if not valid_indices.size:
            return None

        index = valid_indices[np.argmin(np.abs(x_values[valid_indices] - target_x))]
        return float(x_values[index]), float(y_values[index])

    def prepare_for_redraw(self):
        positions = {
            axis: [marker["x"] for marker in self.markers[axis]]
            for axis in self.axes
        }
        self.markers = {axis: [] for axis in self.axes}
        self.dragged_marker = None
        return positions

    def restore_after_redraw(self, positions):
        for axis, target_x_values in positions.items():
            for target_x in target_x_values:
                marker = self.draw_marker(axis, target_x)
                if marker is not None:
                    self.markers[axis].append(marker)


class GraphAxesAnimator:
    def __init__(self, canvas, axes, schedule, cancel_schedule):
        self.canvas = canvas
        self.axes = axes
        self.schedule = schedule
        self.cancel_schedule = cancel_schedule
        self.active = False
        self.after_id = None
        self.settle_after_id = None
        self.artist_alphas = []
        self.steps = 10
        self.interval_ms = 10

    def transition(self, target_positions, visible_axes):
        self.cancel()
        start_positions = [axis.get_position().bounds for axis in self.axes]
        target_positions = tuple(target_positions)
        visible_axes = tuple(visible_axes)
        start_visibility = [axis.get_visible() for axis in self.axes]

        self.artist_alphas = [
            [
                (artist, artist.get_alpha())
                for artist in self._collect_axis_artists(axis)
            ]
            for axis in self.axes
        ]
        start_opacities = [
            0.0 if not was_visible and will_be_visible else 1.0
            for was_visible, will_be_visible in zip(start_visibility, visible_axes)
        ]
        target_opacities = [1.0 if visible else 0.0 for visible in visible_axes]

        for axis, visible in zip(self.axes, visible_axes):
            if visible:
                axis.set_visible(True)

        for artists, opacity in zip(self.artist_alphas, start_opacities):
            self._set_opacity(artists, opacity)

        self.active = True
        step = 0

        def animate():
            nonlocal step
            step += 1
            progress = step / self.steps
            eased_progress = progress * progress * (3 - 2 * progress)
            fade_progress = min(1.0, progress / 0.4)
            eased_fade_progress = fade_progress * fade_progress * (3 - 2 * fade_progress)

            for axis, start, target in zip(
                self.axes,
                start_positions,
                target_positions,
            ):
                position = tuple(
                    start_value + (target_value - start_value) * eased_progress
                    for start_value, target_value in zip(start, target)
                )
                axis.set_position(position)

            for artists, start_opacity, target_opacity in zip(
                self.artist_alphas,
                start_opacities,
                target_opacities,
            ):
                opacity = start_opacity + (
                    target_opacity - start_opacity
                ) * eased_fade_progress
                self._set_opacity(artists, opacity)

            self.canvas.draw_idle()
            if step < self.steps:
                self.after_id = self.schedule(self.interval_ms, animate)
            else:
                for axis, target in zip(self.axes, target_positions):
                    axis.set_position(target)
                for axis, visible in zip(self.axes, visible_axes):
                    axis.set_visible(visible)
                self._restore_artist_alphas()
                self.canvas.draw_idle()
                self.after_id = None
                self.settle_after_id = self.schedule(20, self._finish)

        animate()

    def cancel(self):
        if self.after_id is not None:
            self.cancel_schedule(self.after_id)
            self.after_id = None
        if self.settle_after_id is not None:
            self.cancel_schedule(self.settle_after_id)
            self.settle_after_id = None
        self._restore_artist_alphas()
        self.active = False

    def _finish(self):
        self.settle_after_id = None
        self.active = False

    @staticmethod
    def _collect_axis_artists(axis):
        artists = []
        pending = list(axis.get_children())
        visited = set()

        while pending:
            artist = pending.pop()
            artist_id = id(artist)
            if artist_id in visited:
                continue
            visited.add(artist_id)

            children = artist.get_children()
            if children:
                pending.extend(children)
            elif hasattr(artist, "get_alpha") and hasattr(artist, "set_alpha"):
                artists.append(artist)

        return artists

    @staticmethod
    def _set_opacity(artists, opacity):
        for artist, original_alpha in artists:
            alpha = opacity if original_alpha is None else original_alpha * opacity
            artist.set_alpha(alpha)

    def _restore_artist_alphas(self):
        for artists in self.artist_alphas:
            for artist, original_alpha in artists:
                artist.set_alpha(original_alpha)
        self.artist_alphas = []


def exportGraphDataAndScreenshot(parent, figure, title, headers, rows):
    selected_path = filedialog.asksaveasfilename(
        parent=parent,
        title=title,
        defaultextension=".csv",
        filetypes=(("CSV files", "*.csv"),),
    )
    if not selected_path:
        return

    csv_path = Path(selected_path).with_suffix(".csv")
    screenshot_path = csv_path.with_suffix(".jpeg")
    if screenshot_path.exists() and not messagebox.askyesno(
        "Overwrite screenshot?",
        f"{screenshot_path.name} already exists. Replace it?",
        parent=parent,
    ):
        return

    try:
        with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(headers)
            writer.writerows(rows)
        figure.savefig(
            screenshot_path,
            format="jpeg",
            dpi=150,
            bbox_inches="tight",
        )
    except (OSError, ValueError) as error:
        messagebox.showerror(
            "Export failed",
            f"Could not save the CSV and graph screenshot:\n{error}",
            parent=parent,
        )
        return

    messagebox.showinfo(
        "Export complete",
        f"Saved:\n{csv_path}\n{screenshot_path}",
        parent=parent,
    )
