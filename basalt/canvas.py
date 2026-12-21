import uuid

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, GLib, Gtk

from .color import hex_to_rgba, rgba_to_hex


class Canvas(Gtk.Fixed):
    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.items = {}
        self.edges = []
        self.strokes = []
        self.current_stroke = None
        self.connect_mode = False
        self.background_rgba = None
        self.background_hex = None
        self.stroke_rgba = None
        self.stroke_hex = None
        self.edge_rgba = None
        self.edge_hex = None
        self.pending_from = None
        self.pending_x = 0.0
        self.pending_y = 0.0
        self._connect_start_x = 0.0
        self._connect_start_y = 0.0
        self._press_mode = None
        self._press_item = None
        self._press_start_x = 0.0
        self._press_start_y = 0.0
        self._press_start_vx = 0.0
        self._press_start_vy = 0.0
        self._pan_origin_x = 0.0
        self._pan_origin_y = 0.0

        self.edges_area = Gtk.DrawingArea()
        self.edges_area.set_can_target(False)
        self.edges_area.set_draw_func(self._draw_overlay)
        self.put(self.edges_area, 0, 0)
        self.add_tick_callback(self._sync_edges_area)

        pan = Gtk.GestureDrag()
        pan.set_button(Gdk.BUTTON_MIDDLE)
        pan.connect("drag-begin", self._on_pan_begin)
        pan.connect("drag-update", self._on_pan)
        self.add_controller(pan)

        scroll = Gtk.EventControllerScroll()
        scroll.set_flags(
            Gtk.EventControllerScrollFlags.VERTICAL
            | Gtk.EventControllerScrollFlags.HORIZONTAL
        )
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)

        click = Gtk.GestureClick()
        click.set_button(Gdk.BUTTON_PRIMARY)
        click.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        click.connect("pressed", self._on_press)
        click.connect("released", self._on_release)
        self.add_controller(click)

        motion = Gtk.EventControllerMotion()
        motion.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        motion.connect("motion", self._on_motion)
        self.add_controller(motion)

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
        self.strokes.clear()
        self.current_stroke = None
        self.pending_from = None
        self._press_mode = None
        self._press_item = None
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.stroke_rgba = None
        self.stroke_hex = None
        self.edge_rgba = None
        self.edge_hex = None
        self.edges_area.queue_draw()

    def delete_item(self, item):
        if item.item_id in self.items:
            self.remove(item)
            del self.items[item.item_id]
        self.edges = [
            edge
            for edge in self.edges
            if edge["from"] != item.item_id and edge["to"] != item.item_id
        ]
        self.pending_from = None
        self.edges_area.queue_draw()

    def move_item(self, item):
        self.move(item, item.vx - self.origin_x, item.vy - self.origin_y)
        self.edges_area.queue_draw()

    def set_background(self, rgba):
        self.background_rgba = rgba
        self.background_hex = rgba_to_hex(rgba) if rgba is not None else None
        self.edges_area.queue_draw()

    def set_stroke_color(self, rgba):
        self.stroke_rgba = rgba
        self.stroke_hex = rgba_to_hex(rgba) if rgba is not None else None
        self.edges_area.queue_draw()

    def set_edge_color(self, rgba):
        self.edge_rgba = rgba
        self.edge_hex = rgba_to_hex(rgba) if rgba is not None else None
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
            {
                "id": "edge-" + uuid.uuid4().hex[:8],
                "from": from_id,
                "to": to_id,
                "color": self.edge_hex,
            }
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

    def _interactive_at(self, item, x, y):
        if not hasattr(item, "title_entry"):
            return False
        rx = x - (item.vx - self.origin_x)
        ry = y - (item.vy - self.origin_y)
        header_height = item.header.get_height() or 40
        if ry <= header_height:
            return rx > 40
        return True

    def _sync_edges_area(self, widget, frame_clock):
        w = self.get_width()
        h = self.get_height()
        if w > 0 and h > 0 and (
            self.edges_area.get_width() != w or self.edges_area.get_height() != h
        ):
            self.edges_area.set_size_request(w, h)
        return True

    def _apply_origin(self, dx, dy):
        self.origin_x += dx
        self.origin_y += dy
        for item in self.items.values():
            self.move_item(item)
        self.edges_area.queue_draw()

    def _on_scroll(self, controller, dx, dy):
        self._apply_origin(dx, dy)
        return True

    def _on_pan_begin(self, gesture, x, y):
        self._pan_origin_x = self.origin_x
        self._pan_origin_y = self.origin_y

    def _on_pan(self, gesture, dx, dy):
        self.origin_x = self._pan_origin_x - dx
        self.origin_y = self._pan_origin_y - dy
        for item in self.items.values():
            self.move_item(item)
        self.edges_area.queue_draw()

    def _on_press(self, gesture, n_press, x, y):
        if self._press_mode is not None:
            return
        item = self.get_item_at(x, y)
        if item is not None and getattr(item, "path", None) and n_press >= 2:
            uri = GLib.filename_to_uri(str(item.path))
            Gtk.show_uri(self.get_root(), uri, Gdk.CURRENT_TIME)
            return
        if item is not None and self._interactive_at(item, x, y):
            return
        self._press_start_x = x
        self._press_start_y = y
        if item is None:
            self._press_mode = "draw"
            return
        self._press_item = item
        if self.connect_mode:
            self._press_mode = "connect"
            self.begin_connection(item, x, y)
        else:
            self._press_mode = "move"
            self._press_start_vx = item.vx
            self._press_start_vy = item.vy
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_motion(self, controller, x, y):
        if self._press_mode is None:
            return
        dx = x - self._press_start_x
        dy = y - self._press_start_y
        if self._press_mode == "move" and self._press_item is not None:
            self._press_item.vx = round(self._press_start_vx + dx)
            self._press_item.vy = round(self._press_start_vy + dy)
            self.move_item(self._press_item)
        elif self._press_mode == "connect":
            self.update_connection(dx, dy)
        elif self._press_mode == "draw":
            if self.current_stroke is None:
                if abs(dx) < 3 and abs(dy) < 3:
                    return
                self.current_stroke = {
                    "id": "stroke-" + uuid.uuid4().hex[:8],
                    "color": self.stroke_hex,
                    "points": [
                        [self._press_start_x + self.origin_x, self._press_start_y + self.origin_y]
                    ],
                }
            self.current_stroke["points"].append([x + self.origin_x, y + self.origin_y])
            self.edges_area.queue_draw()

    def _on_release(self, gesture, n_press, x, y):
        if self._press_mode == "connect":
            self.end_connection()
        elif self._press_mode == "draw" and self.current_stroke is not None:
            self.strokes.append(self.current_stroke)
            self.current_stroke = None
            self.edges_area.queue_draw()
        self._press_mode = None
        self._press_item = None

    def begin_connection(self, item, x, y):
        self.pending_from = item.item_id
        self._connect_start_x = x
        self._connect_start_y = y
        self.pending_x = x
        self.pending_y = y
        self.edges_area.queue_draw()

    def update_connection(self, dx, dy):
        if self.pending_from is None:
            return
        self.pending_x = self._connect_start_x + dx
        self.pending_y = self._connect_start_y + dy
        self.edges_area.queue_draw()

    def end_connection(self):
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

    def _set_ink_color(self, cr, rgba, alpha):
        if rgba is not None:
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, alpha)
        else:
            cr.set_source_rgba(0.45, 0.45, 0.45, alpha)

    def _item_color(self, item):
        value = item.get("color")
        return hex_to_rgba(value) if value else None

    def _draw_stroke(self, cr, points):
        if not points:
            return
        x = points[0][0] - self.origin_x
        y = points[0][1] - self.origin_y
        if len(points) == 1:
            cr.new_sub_path()
            cr.arc(x, y, 1.5, 0, 2 * 3.14159265)
            cr.fill()
            return
        cr.move_to(x, y)
        for px, py in points[1:]:
            cr.line_to(px - self.origin_x, py - self.origin_y)
        cr.stroke()

    def _draw_overlay(self, area, cr, w, h):
        if self.background_rgba is not None:
            cr.set_source_rgba(
                self.background_rgba.red,
                self.background_rgba.green,
                self.background_rgba.blue,
                1.0,
            )
            cr.paint()
        cr.set_line_width(2.0)
        for edge in self.edges:
            source = self.items.get(edge["from"])
            target = self.items.get(edge["to"])
            if source is None or target is None:
                continue
            ax, ay = self._center(source)
            bx, by = self._center(target)
            self._set_ink_color(cr, self._item_color(edge), 0.6)
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            cr.stroke()
        if self.pending_from is not None:
            source = self.items.get(self.pending_from)
            if source is not None:
                ax, ay = self._center(source)
                self._set_ink_color(cr, self.edge_rgba, 0.6)
                cr.set_dash([6, 4], 0)
                cr.move_to(ax, ay)
                cr.line_to(self.pending_x, self.pending_y)
                cr.stroke()
                cr.set_dash([], 0)
        cr.set_line_width(2.5)
        for stroke in self.strokes:
            self._set_ink_color(cr, self._item_color(stroke), 0.9)
            self._draw_stroke(cr, stroke["points"])
        if self.current_stroke is not None:
            self._set_ink_color(cr, self.stroke_rgba, 0.9)
            self._draw_stroke(cr, self.current_stroke["points"])
