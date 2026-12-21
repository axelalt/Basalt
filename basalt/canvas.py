import math
import uuid

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, GLib, Gtk

from .color import hex_to_rgba, rgba_to_hex

STROKE_WIDTHS = [1.5, 2.5, 4.5]
EDGE_WIDTHS = [1.0, 2.0, 3.5]


class Canvas(Gtk.Overlay):
    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.items_area = Gtk.Fixed()
        self.items_area.set_hexpand(True)
        self.items_area.set_vexpand(True)
        self.items_area.set_size_request(0, 0)
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.items = {}
        self.edges = []
        self.strokes = []
        self.current_stroke = None
        self.connect_mode = False
        self.pan_mode = False
        self.background_rgba = None
        self.background_hex = None
        self.stroke_rgba = None
        self.stroke_hex = None
        self.edge_rgba = None
        self.edge_hex = None
        self.stroke_width_index = 1
        self.edge_width_index = 1
        self.pending_from = None
        self.selected_item = None
        self.selected_ink = None
        self.hover_ink = None
        self.on_select = None
        self.on_note_pinned = None
        self.on_before_change = None
        self._move_recorded = False
        self._context_popover = None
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
        self.edges_area.set_hexpand(True)
        self.edges_area.set_vexpand(True)
        self.edges_area.set_draw_func(self._draw_overlay)
        self.set_child(self.edges_area)
        self.add_overlay(self.items_area)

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

        right_click = Gtk.GestureClick()
        right_click.set_button(Gdk.BUTTON_SECONDARY)
        right_click.connect("pressed", self._on_right_press)
        self.add_controller(right_click)

        motion = Gtk.EventControllerMotion()
        motion.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        motion.connect("motion", self._on_motion)
        self.add_controller(motion)

    def add_item(self, item, vx, vy):
        item.canvas = self
        item.vx = vx
        item.vy = vy
        self.items[item.item_id] = item
        self.items_area.put(item, vx - self.origin_x, vy - self.origin_y)
        self.edges_area.queue_draw()

    def clear(self):
        for item in list(self.items.values()):
            if hasattr(item, "_normal_size_request"):
                self._restore_open_item(item)
            self.items_area.remove(item)
        self.items.clear()
        self.edges.clear()
        self.strokes.clear()
        self.current_stroke = None
        self.pending_from = None
        self.selected_item = None
        self.selected_ink = None
        self.hover_ink = None
        self._move_recorded = False
        self._press_mode = None
        self._press_item = None
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.stroke_rgba = None
        self.stroke_hex = None
        self.edge_rgba = None
        self.edge_hex = None
        self.stroke_width_index = 1
        self.edge_width_index = 1
        self.edges_area.queue_draw()

    def delete_item(self, item):
        if item.item_id in self.items:
            if hasattr(item, "_normal_size_request"):
                self._restore_open_item(item)
            self.items_area.remove(item)
            del self.items[item.item_id]
        self.edges = [
            edge
            for edge in self.edges
            if edge["from"] != item.item_id and edge["to"] != item.item_id
        ]
        self.pending_from = None
        if self.selected_item is item:
            self.selected_item = None
        if self.selected_ink is not None:
            ink_exists = any(
                ink["id"] == self.selected_ink["id"]
                for ink in self.edges + self.strokes
            )
            if not ink_exists:
                self.selected_ink = None
        self.hover_ink = None
        self.edges_area.queue_draw()

    def _restore_open_item(self, item):
        if not hasattr(item, "_normal_size_request"):
            return
        if item.get_parent() is self:
            self.remove_overlay(item)
        item.set_size_request(*item._normal_size_request)
        item.set_hexpand(item._normal_hexpand)
        item.set_vexpand(item._normal_vexpan)
        self.items_area.put(item, item.vx - self.origin_x, item.vy - self.origin_y)
        del item._normal_size_request
        del item._normal_hexpand
        del item._normal_vexpan

    def open_item(self, item):
        if hasattr(item, "_normal_size_request") and item.get_parent() is self:
            self.select_item(item)
            return
        if not hasattr(item, "_normal_size_request"):
            item._normal_size_request = item.get_size_request()
            item._normal_hexpand = item.get_hexpand()
            item._normal_vexpan = item.get_vexpand()
        self.select_item(item)
        self.items_area.remove(item)
        item.set_size_request(0, 0)
        item.set_hexpand(True)
        item.set_vexpand(True)
        self.add_overlay(item)
        self.edges_area.queue_draw()

    def select_item(self, item):
        if self.selected_item is not None and self.selected_item is not item:
            self._restore_open_item(self.selected_item)
        if self.selected_item is not None and hasattr(self.selected_item, "set_selected"):
            self.selected_item.set_selected(False)
        self.selected_item = item
        if item is not None and hasattr(item, "set_selected"):
            item.set_selected(True)
        if self.on_select is not None:
            self.on_select(item)
        self.edges_area.queue_draw()

    def center_item(self, item):
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return
        requested_width, requested_height = item.get_size_request()
        item_width = item.get_width() or requested_width or 300
        item_height = item.get_height() or requested_height or 240
        self.origin_x = item.vx + item_width / 2 - width / 2
        self.origin_y = item.vy + item_height / 2 - height / 2
        for current in self.items.values():
            self.move_item(current)
        self.edges_area.queue_draw()

    def move_item(self, item):
        self.items_area.move(item, item.vx - self.origin_x, item.vy - self.origin_y)
        self.edges_area.queue_draw()

    def set_background(self, rgba):
        self.background_rgba = rgba
        self.background_hex = rgba_to_hex(rgba) if rgba is not None else None
        self.edges_area.queue_draw()

    @property
    def stroke_width(self):
        return STROKE_WIDTHS[self.stroke_width_index]

    @property
    def edge_width(self):
        return EDGE_WIDTHS[self.edge_width_index]

    def set_stroke_width_index(self, index):
        self.stroke_width_index = max(0, min(len(STROKE_WIDTHS) - 1, int(index)))
        if self.selected_ink and self.selected_ink["type"] == "stroke":
            for stroke in self.strokes:
                if stroke["id"] == self.selected_ink["id"]:
                    stroke["width"] = self.stroke_width
        self.edges_area.queue_draw()

    def set_edge_width_index(self, index):
        self.edge_width_index = max(0, min(len(EDGE_WIDTHS) - 1, int(index)))
        if self.selected_ink and self.selected_ink["type"] == "edge":
            for edge in self.edges:
                if edge["id"] == self.selected_ink["id"]:
                    edge["width"] = self.edge_width
        self.edges_area.queue_draw()

    def set_stroke_color(self, rgba):
        self.stroke_rgba = rgba
        self.stroke_hex = rgba_to_hex(rgba) if rgba is not None else None
        if self.selected_ink and self.selected_ink["type"] == "stroke":
            for stroke in self.strokes:
                if stroke["id"] == self.selected_ink["id"]:
                    stroke["color"] = self.stroke_hex
        self.edges_area.queue_draw()

    def set_edge_color(self, rgba):
        self.edge_rgba = rgba
        self.edge_hex = rgba_to_hex(rgba) if rgba is not None else None
        if self.selected_ink and self.selected_ink["type"] == "edge":
            for edge in self.edges:
                if edge["id"] == self.selected_ink["id"]:
                    edge["color"] = self.edge_hex
        self.edges_area.queue_draw()

    def set_pan_mode(self, active):
        self.pan_mode = active
        self._press_mode = None
        self._press_item = None
        self.set_cursor(Gdk.Cursor.new_from_name("grab") if active else None)

    def set_connect_mode(self, active):
        self.connect_mode = active
        self.pending_from = None
        self.edges_area.queue_draw()

    def toggle_edge(self, from_id, to_id):
        pair = {from_id, to_id}
        for edge in list(self.edges):
            if {edge["from"], edge["to"]} == pair:
                if self.on_before_change is not None:
                    self.on_before_change()
                self.edges.remove(edge)
                if self.selected_ink and self.selected_ink["type"] == "edge" and self.selected_ink["id"] == edge["id"]:
                    self.selected_ink = None
                self.edges_area.queue_draw()
                return
        if self.on_before_change is not None:
            self.on_before_change()
        self.edges.append(
            {
                "id": "edge-" + uuid.uuid4().hex[:8],
                "from": from_id,
                "to": to_id,
                "color": self.edge_hex,
                "width": self.edge_width,
            }
        )
        self.edges_area.queue_draw()

    @staticmethod
    def _distance_to_segment(px, py, ax, ay, bx, by):
        dx = bx - ax
        dy = by - ay
        if dx == 0 and dy == 0:
            return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
        t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        return ((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2) ** 0.5

    def _ink_at(self, x, y):
        threshold = 8.0
        for edge in reversed(self.edges):
            source = self.items.get(edge["from"])
            target = self.items.get(edge["to"])
            if source is None or target is None:
                continue
            (sx, sy), (tx, ty) = self._edge_endpoints(source, target)
            if self._distance_to_segment(x, y, sx, sy, tx, ty) <= threshold:
                return {"type": "edge", "id": edge["id"]}
        for stroke in reversed(self.strokes):
            points = stroke["points"]
            if len(points) == 1:
                px = points[0][0] - self.origin_x
                py = points[0][1] - self.origin_y
                if ((x - px) ** 2 + (y - py) ** 2) ** 0.5 <= threshold:
                    return {"type": "stroke", "id": stroke["id"]}
                continue
            for start, end in zip(points, points[1:]):
                if self._distance_to_segment(
                    x,
                    y,
                    start[0] - self.origin_x,
                    start[1] - self.origin_y,
                    end[0] - self.origin_x,
                    end[1] - self.origin_y,
                ) <= threshold:
                    return {"type": "stroke", "id": stroke["id"]}
        return None

    def get_item_at(self, x, y):
        if self.selected_item is not None and hasattr(self.selected_item, "_normal_size_request"):
            return self.selected_item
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
        if bool(gesture.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK):
            self.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
            self._press_start_x = x
            self._press_start_y = y
            self._press_mode = "pan"
            self._pan_origin_x = self.origin_x
            self._pan_origin_y = self.origin_y
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            return
        item = self.get_item_at(x, y)
        if item is not None:
            self.selected_ink = None
        if item is not None and getattr(item, "path", None) and n_press >= 2:
            uri = GLib.filename_to_uri(str(item.path))
            Gtk.show_uri(self.get_root(), uri, Gdk.CURRENT_TIME)
            return
        if item is not None and hasattr(item, "title_entry") and n_press == 1:
            self.select_item(item)
        if item is not None and hasattr(item, "_normal_size_request"):
            return
        if item is not None and self._interactive_at(item, x, y):
            return
        if item is not None and getattr(item, "pinned", False) and not self.connect_mode:
            return
        self._press_start_x = x
        self._press_start_y = y
        if item is None and self.pan_mode:
            self.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
            self._press_mode = "pan"
            self._pan_origin_x = self.origin_x
            self._pan_origin_y = self.origin_y
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            return
        if item is None:
            ink = self._ink_at(x, y)
            if ink is not None:
                self.selected_ink = ink
                self.edges_area.queue_draw()
                gesture.set_state(Gtk.EventSequenceState.CLAIMED)
                return
            self.selected_ink = None
            self._press_mode = "draw"
            return
        self._press_item = item
        if self.connect_mode:
            self._press_mode = "connect"
            self.begin_connection(item, x, y)
        else:
            self._press_mode = "move"
            self._move_recorded = False
            self._press_start_vx = item.vx
            self._press_start_vy = item.vy
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_right_press(self, gesture, n_press, x, y):
        item = self.get_item_at(x, y)
        if item is None or not hasattr(item, "title_entry"):
            return
        self.select_item(item)
        if self._context_popover is not None:
            self._context_popover.popdown()
            self._context_popover = None
        popover = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)
        pin_button = Gtk.Button(label="Defixează nota" if item.pinned else "Fixează nota")

        def on_pin(button):
            if self.on_before_change is not None:
                self.on_before_change()
            item.set_pinned(not item.pinned)
            popover.popdown()
            self._context_popover = None
            if self.on_note_pinned is not None:
                self.on_note_pinned(item)

        pin_button.connect("clicked", on_pin)
        box.append(pin_button)
        open_button = Gtk.Button(label="Deschide nota")

        def on_open(button):
            self.select_item(item)
            popover.popdown()
            self._context_popover = None

        open_button.connect("clicked", on_open)
        box.append(open_button)
        close_button = Gtk.Button(label="Închide nota")

        def on_close(button):
            self.select_item(None)
            popover.popdown()
            self._context_popover = None

        close_button.connect("clicked", on_close)
        box.append(close_button)
        popover.set_child(box)
        popover.connect("closed", lambda p: p.unparent())
        popover.set_parent(self)
        rect = Gdk.Rectangle()
        rect.x = int(x)
        rect.y = int(y)
        rect.width = 1
        rect.height = 1
        popover.set_pointing_to(rect)
        popover.present()
        self._context_popover = popover

    def _on_motion(self, controller, x, y):
        if self._press_mode is None:
            ink = self._ink_at(x, y)
            if ink != self.hover_ink:
                self.hover_ink = ink
                self.edges_area.queue_draw()
            return
        dx = x - self._press_start_x
        dy = y - self._press_start_y
        if self._press_mode == "move" and self._press_item is not None:
            if not self._move_recorded and (dx != 0 or dy != 0):
                if self.on_before_change is not None:
                    self.on_before_change()
                self._move_recorded = True
            self._press_item.vx = round(self._press_start_vx + dx)
            self._press_item.vy = round(self._press_start_vy + dy)
            self.move_item(self._press_item)
        elif self._press_mode == "connect":
            self.update_connection(dx, dy)
        elif self._press_mode == "pan":
            self.origin_x = self._pan_origin_x - dx
            self.origin_y = self._pan_origin_y - dy
            for item in self.items.values():
                self.move_item(item)
            self.edges_area.queue_draw()
        elif self._press_mode == "draw":
            if self.current_stroke is None:
                if abs(dx) < 3 and abs(dy) < 3:
                    return
                if self.on_before_change is not None:
                    self.on_before_change()
                self.current_stroke = {
                    "id": "stroke-" + uuid.uuid4().hex[:8],
                    "color": self.stroke_hex,
                    "width": self.stroke_width,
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
        self._move_recorded = False
        if self.pan_mode:
            self.set_cursor(Gdk.Cursor.new_from_name("grab"))
        else:
            self.set_cursor(None)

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

    def _rect_edge_point(self, item, toward_x, toward_y):
        cx, cy = self._center(item)
        dx = toward_x - cx
        dy = toward_y - cy
        if dx == 0 and dy == 0:
            return cx, cy
        half_w = max(item.get_width() / 2, 1)
        half_h = max(item.get_height() / 2, 1)
        scale_x = half_w / abs(dx) if dx else float("inf")
        scale_y = half_h / abs(dy) if dy else float("inf")
        scale = min(scale_x, scale_y)
        return cx + dx * scale, cy + dy * scale

    def _edge_endpoints(self, source, target):
        ax, ay = self._center(source)
        bx, by = self._center(target)
        start = self._rect_edge_point(source, bx, by)
        end = self._rect_edge_point(target, ax, ay)
        return start, end

    def _arrow_head_points(self, tip_x, tip_y, from_x, from_y, size=10):
        angle = math.atan2(tip_y - from_y, tip_x - from_x)
        return [
            (
                tip_x - size * math.cos(angle + offset),
                tip_y - size * math.sin(angle + offset),
            )
            for offset in (-0.5, 0.5)
        ]

    def _draw_arrow_head(self, cr, tip_x, tip_y, from_x, from_y):
        for point in self._arrow_head_points(tip_x, tip_y, from_x, from_y):
            cr.move_to(tip_x, tip_y)
            cr.line_to(*point)
        cr.stroke()

    def _item_width(self, item, default):
        value = item.get("width")
        return value if value is not None else default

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
        for edge in self.edges:
            source = self.items.get(edge["from"])
            target = self.items.get(edge["to"])
            if source is None or target is None:
                continue
            (sx, sy), (tx, ty) = self._edge_endpoints(source, target)
            selected = self.selected_ink and self.selected_ink["type"] == "edge" and self.selected_ink["id"] == edge["id"]
            hovered = self.hover_ink and self.hover_ink["type"] == "edge" and self.hover_ink["id"] == edge["id"]
            if selected or hovered:
                cr.set_line_width(self._item_width(edge, EDGE_WIDTHS[1]) + 6)
                cr.set_source_rgba(0.21, 0.52, 0.89, 0.25 if selected else 0.14)
                cr.move_to(sx, sy)
                cr.line_to(tx, ty)
                cr.stroke()
            cr.set_line_width(self._item_width(edge, EDGE_WIDTHS[1]))
            self._set_ink_color(cr, self._item_color(edge), 0.6)
            cr.move_to(sx, sy)
            cr.line_to(tx, ty)
            cr.stroke()
            self._draw_arrow_head(cr, tx, ty, sx, sy)
        if self.pending_from is not None:
            source = self.items.get(self.pending_from)
            if source is not None:
                sx, sy = self._rect_edge_point(source, self.pending_x, self.pending_y)
                cr.set_line_width(self.edge_width)
                self._set_ink_color(cr, self.edge_rgba, 0.6)
                cr.set_dash([6, 4], 0)
                cr.move_to(sx, sy)
                cr.line_to(self.pending_x, self.pending_y)
                cr.stroke()
                cr.set_dash([], 0)
        for stroke in self.strokes:
            selected = self.selected_ink and self.selected_ink["type"] == "stroke" and self.selected_ink["id"] == stroke["id"]
            hovered = self.hover_ink and self.hover_ink["type"] == "stroke" and self.hover_ink["id"] == stroke["id"]
            if selected or hovered:
                cr.set_line_width(self._item_width(stroke, STROKE_WIDTHS[1]) + 6)
                cr.set_source_rgba(0.21, 0.52, 0.89, 0.25 if selected else 0.14)
                self._draw_stroke(cr, stroke["points"])
            cr.set_line_width(self._item_width(stroke, STROKE_WIDTHS[1]))
            self._set_ink_color(cr, self._item_color(stroke), 0.9)
            self._draw_stroke(cr, stroke["points"])
        if self.current_stroke is not None:
            cr.set_line_width(self.stroke_width)
            self._set_ink_color(cr, self.stroke_rgba, 0.9)
            self._draw_stroke(cr, self.current_stroke["points"])
