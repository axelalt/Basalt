import uuid

import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk


class Canvas(Gtk.Fixed):
    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.items = {}
        self.edges = []
        self.connect_mode = False
        self.pending_from = None
        self.pending_x = 0.0
        self.pending_y = 0.0

        self.edges_area = Gtk.DrawingArea()
        self.edges_area.set_can_target(False)
        self.edges_area.set_draw_func(self._draw_edges)
        self.put(self.edges_area, 0, 0)
        self.add_tick_callback(self._sync_edges_area)

        pan = Gtk.GestureDrag()
        pan.connect("drag-update", self._on_pan)
        self.add_controller(pan)

        connect = Gtk.GestureDrag()
        connect.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        connect.connect("drag-begin", self._on_connect_begin)
        connect.connect("drag-update", self._on_connect_update)
        connect.connect("drag-end", self._on_connect_end)
        self.add_controller(connect)

    def add_item(self, item, vx, vy):
        item.canvas = self
        item.vx = vx
        item.vy = vy
        self.items[item.item_id] = item
        self.put(item, vx - self.origin_x, vy - self.origin_y)
        self.edges_area.queue_draw()

    def clear(self):
        for item in list(self.items.values()):
            self.remove(item)
        self.items.clear()
        self.edges.clear()
        self.pending_from = None
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.edges_area.queue_draw()

    def move_item(self, item):
        self.move(item, item.vx - self.origin_x, item.vy - self.origin_y)
        self.edges_area.queue_draw()

    def set_connect_mode(self, active):
        self.connect_mode = active
        self.pending_from = None
        self.edges_area.queue_draw()

    def toggle_edge(self, from_id, to_id):
        pair = {from_id, to_id}
        for edge in list(self.edges):
            if {edge["from"], edge["to"]} == pair:
                self.edges.remove(edge)
                self.edges_area.queue_draw()
                return
        self.edges.append(
            {"id": "edge-" + uuid.uuid4().hex[:8], "from": from_id, "to": to_id}
        )
        self.edges_area.queue_draw()

    def get_item_at(self, x, y):
        for item in self.items.values():
            ix = item.vx - self.origin_x
            iy = item.vy - self.origin_y
            if (
                ix <= x <= ix + item.get_width()
                and iy <= y <= iy + item.get_height()
            ):
                return item
        return None

    def _sync_edges_area(self, widget, frame_clock):
        w = self.get_width()
        h = self.get_height()
        if w > 0 and h > 0 and (
            self.edges_area.get_width() != w or self.edges_area.get_height() != h
        ):
            self.edges_area.set_size_request(w, h)
        return True

    def _on_pan(self, gesture, dx, dy):
        if self.connect_mode:
            return
        self.origin_x -= dx
        self.origin_y -= dy
        for item in self.items.values():
            self.move_item(item)

    def _on_connect_begin(self, gesture, x, y):
        if not self.connect_mode:
            return
        item = self.get_item_at(x, y)
        if item is None:
            return
        self.pending_from = item.item_id
        self.pending_x = x
        self.pending_y = y
        self.edges_area.queue_draw()

    def _on_connect_update(self, gesture, dx, dy):
        if self.pending_from is None:
            return
        self.pending_x += dx
        self.pending_y += dy
        self.edges_area.queue_draw()

    def _on_connect_end(self, gesture, velocity_x, velocity_y):
        if self.pending_from is None:
            return
        target = self.get_item_at(self.pending_x, self.pending_y)
        if target is not None and target.item_id != self.pending_from:
            self.toggle_edge(self.pending_from, target.item_id)
        self.pending_from = None
        self.edges_area.queue_draw()

    def _center(self, item):
        return (
            item.vx - self.origin_x + item.get_width() / 2,
            item.vy - self.origin_y + item.get_height() / 2,
        )

    def _draw_edges(self, area, cr, w, h):
        get_color = getattr(area, "get_color", None)
        if get_color is not None:
            color = get_color()
            cr.set_source_rgba(color.red, color.green, color.blue, 0.6)
        else:
            cr.set_source_rgba(0.45, 0.45, 0.45, 0.6)
        cr.set_line_width(2.0)
        for edge in self.edges:
            source = self.items.get(edge["from"])
            target = self.items.get(edge["to"])
            if source is None or target is None:
                continue
            ax, ay = self._center(source)
            bx, by = self._center(target)
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            cr.stroke()
        if self.pending_from is not None:
            source = self.items.get(self.pending_from)
            if source is not None:
                ax, ay = self._center(source)
                cr.set_dash([6, 4], 0)
                cr.move_to(ax, ay)
                cr.line_to(self.pending_x, self.pending_y)
                cr.stroke()
                cr.set_dash([], 0)
