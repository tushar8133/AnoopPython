
import csv
import math
from pathlib import Path
from tkinter import filedialog, messagebox
from matplotlib.ticker import FuncFormatter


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
    axis.xaxis.set_major_formatter(
        FuncFormatter(
            lambda value, _: f"{value * axis_unit_hz / 1e9:.9g}"
        )
    )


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
