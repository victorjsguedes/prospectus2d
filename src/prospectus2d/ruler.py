"""Transient two-point measurement in product coordinates."""
from math import hypot

from matplotlib.lines import Line2D
from matplotlib.text import Annotation


class Ruler:
    def __init__(self, app):
        self.app = app
        self.model = None
        self.connections = []
        self.escape = None
        self.background = None
        self.start = self.end = None
        self.fixed = False

    def activate(self, model):
        self.stop()
        self.model = model
        self.app.update_tool_buttons()
        canvas = self.app.canvas
        for event, callback in (("button_press_event", self.click), ("motion_notify_event", self.move),
                                ("draw_event", self.redraw)):
            self.connections.append(canvas.mpl_connect(event, callback))
        self.escape = self.app.bind("<Escape>", self.stop, add="+")
        canvas.get_tk_widget().focus_set()
        self.app.status.set("Ruler · Click two points to measure. Press Esc to clear.")
        canvas.draw_idle()

    def stop(self, event=None):
        if self.model is None:
            return
        for connection in self.connections:
            self.app.canvas.mpl_disconnect(connection)
        self.connections.clear()
        self.app.unbind("<Escape>", self.escape)
        self.model = self.start = self.end = self.background = None
        self.fixed = False
        self.app.update_tool_buttons()
        self.app.status.set("")
        self.app.canvas.draw_idle()

    def point(self, event):
        if (self.app.fig.axes and event.inaxes is self.app.fig.axes[0] and not self.app.toolbar.mode
                and event.xdata is not None and event.ydata is not None):
            return event.xdata, event.ydata

    def click(self, event):
        point = self.point(event)
        if event.button != 1 or point is None:
            return
        if self.start is None or self.fixed:
            self.start = self.end = point
            self.fixed = False
        else:
            self.end = point
            self.fixed = True
        self.update_overlay()

    def move(self, event):
        if self.start is not None and not self.fixed:
            point = self.point(event)
            if point is not None:
                self.end = point
                self.update_overlay()

    def redraw(self, event):
        canvas = self.app.canvas
        if event.canvas is canvas and not canvas.is_saving() and self.app.fig.axes:
            self.background = canvas.copy_from_bbox(self.app.fig.axes[0].bbox)
            self.paint()

    def update_overlay(self):
        canvas = self.app.canvas
        if self.background is None:
            canvas.draw_idle()
            return
        canvas.restore_region(self.background)
        self.paint()
        canvas.blit(self.app.fig.axes[0].bbox)

    def paint(self):
        if self.start is None:
            return
        ax = self.app.fig.axes[0]
        x, y = self.start
        u, v = self.end
        line = Line2D([x, u], [y, v], transform=ax.transData, color="#932e16",
                      marker="o", markeredgecolor="white", markersize=5, linewidth=1.6)
        value = f"{hypot(u-x, v-y):.2f}".rstrip("0").rstrip(".")
        label = Annotation(value, ((x+u)/2, (y+v)/2), xycoords=ax.transData,
                           textcoords="offset points", xytext=(0, 4), ha="center",
                           bbox=dict(facecolor="white", edgecolor="#932e16", pad=2))
        for artist in (line, label):
            artist.axes = ax
            artist.set_figure(self.app.fig)
            artist.set_clip_path(ax.patch)
            artist.set_clip_on(True)
            ax.draw_artist(artist)

