# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Tabla editable en el lienzo: dibujo, selección de celdas, escritura, líneas interiores y menú.
Parte de PageCanvas (ui/canvas.py). Los datos y las reglas de color están en core/table.py.

Uso: con la tabla seleccionada, un clic dentro elige una celda (Shift o arrastrar = varias); doble clic,
Intro o F2 escribe; Tab / Shift+Tab pasan de celda; arrastrar una línea interior cambia anchos y altos;
la tabla se mueve arrastrando su borde. El lápiz y el bote de la barra de formato cambian los bordes y el
relleno de la tabla, o de las celdas elegidas."""
from PyQt6.QtCore import QRectF, QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPen, QTextOption
from PyQt6.QtWidgets import QPlainTextEdit, QInputDialog

from core import table as tb
from core.i18n import T, Tf
from core.logger import log
from models.annotation import Ann
from ui.icons import get_icon
from ui.styles import C


def table_rect(a) -> QRectF:
    return QRectF(min(a.x1, a.x2), min(a.y1, a.y2), abs(a.x2 - a.x1), abs(a.y2 - a.y1))


def qfont(spec, k) -> QFont:
    f = QFont(spec["font"]); f.setPixelSize(max(1, round(spec["size"] * k)))
    f.setBold(bool(spec["bold"])); f.setItalic(bool(spec["italic"]))
    return f


def paint_table(p, r: QRectF, t: dict, k: float, op=1.0, skip_text=None):
    """Dibuja la tabla `t` en el rectángulo `r` (píxeles); k = píxeles por punto (letra y grosores)."""
    p.save(); p.setOpacity(op)
    xs, ys = tb.edges(t["cw"], r.left(), r.width()), tb.edges(t["rh"], r.top(), r.height())
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(t["rows"]):                                  # rellenos
        for j in range(t["cols"]):
            f = tb.fill_of(t, i, j)
            if f: p.fillRect(QRectF(xs[j], ys[i], xs[j + 1] - xs[j], ys[i + 1] - ys[i]), QColor(f))
    pad = 2 * k
    for i in range(t["rows"]):                                  # texto
        for j in range(t["cols"]):
            txt = tb.cell(t, i, j).get("text", "")
            if not txt or skip_text == (i, j): continue
            spec = tb.font_of(t, i, j)
            p.setFont(qfont(spec, k)); p.setPen(QColor(tb.text_color_of(t, i, j)))
            al = {"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(spec["align"], Qt.AlignmentFlag.AlignLeft)
            rc = QRectF(xs[j] + pad, ys[i] + pad, xs[j + 1] - xs[j] - 2 * pad, ys[i + 1] - ys[i] - 2 * pad)
            p.drawText(rc, int(al.value | Qt.AlignmentFlag.AlignTop.value | Qt.TextFlag.TextWordWrap.value), txt)

    def pen(g):
        b = t["borders"][g]; q = QPen(QColor(b["color"]), max(1.0, b["width"] * k)); q.setCapStyle(Qt.PenCapStyle.SquareCap)
        return q
    p.setBrush(Qt.BrushStyle.NoBrush)
    if t["borders"]["h"]["width"] > 0:
        p.setPen(pen("h"))
        for y in ys[1:-1]: p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
    if t["borders"]["v"]["width"] > 0:
        p.setPen(pen("v"))
        for x in xs[1:-1]: p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
    if t["borders"]["outer"]["width"] > 0:
        p.setPen(pen("outer")); p.drawRect(r)
    elif t.get("hl_outer") and t["borders"]["h"]["width"] > 0:          # «solo horizontales»: arriba y abajo
        p.setPen(pen("h")); p.drawLine(r.topLeft(), r.topRight()); p.drawLine(r.bottomLeft(), r.bottomRight())
    p.restore()


class CellEdit(QPlainTextEdit):
    """Editor de una celda: Tab / Shift+Tab pasan de celda, Esc termina."""
    move = pyqtSignal(int)          # +1 / -1: siguiente o anterior
    done = pyqtSignal()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.move.emit(-1 if ev.key() == Qt.Key.Key_Backtab or ev.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1); return
        if ev.key() == Qt.Key.Key_Escape:
            self.done.emit(); return
        super().keyPressEvent(ev)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        self.done.emit()


class TableMixin:
    _tsel = None            # [tabla, f0, c0, f1, c1]: celdas elegidas
    _tline = None           # arrastre de una línea interior
    _tdrag = False
    _tedit = None           # (editor, tabla, fila, columna)

    # ── crear ──
    def make_table(self, p1, p2, rows=3, cols=3, style="header"):
        """Tabla nueva en el recuadro p1-p2 (un clic: tamaño según filas y columnas)."""
        x, y = min(p1.x(), p2.x()), min(p1.y(), p2.y())
        w, h = abs(p2.x() - p1.x()), abs(p2.y() - p1.y())
        if w < 20 or h < 12:
            w, h = cols * 80 * Ann.SCALE, rows * 20 * Ann.SCALE
        a = Ann("table", x1=x, y1=y, x2=x + w, y2=y + h, stroke=self.p_stroke.name(), stroke_width=0.75,
                opacity=self.p_opacity)
        a.table = tb.new_table(rows, cols, style, "#000000")
        a.table["size"] = max(6, min(int(self.p_fsize), 24)); a.table["font"] = self.p_fname
        return a

    def _ask_table(self, p1, p2):
        from dialogs.table_dialog import TableDialog
        dlg = TableDialog(self)
        if not dlg.exec(): return None
        return self.make_table(p1, p2, dlg.rows, dlg.cols, dlg.style)

    # ── selección de celdas ──
    def _tsel_of(self, a):
        s = self._tsel
        return s if s and s[0] is a and a in self.anns and a.selected else None

    def _scope(self, a):
        """Celdas a las que se aplica el formato: las elegidas, o todas (toda la tabla)."""
        s = self._tsel_of(a)
        return list(tb.cells_in(a.table, *s[1:])) if s else None

    def _scope_msg(self, a):
        cells = self._scope(a)
        self._status(T("Formato: toda la tabla") if cells is None else
                     (T("Formato: 1 celda") if len(cells) == 1 else Tf("Formato: {0} celdas", len(cells))))

    def _line_at(self, a, pt, tol=4):
        r = table_rect(a); t = a.table
        if not r.adjusted(-1, -1, 1, 1).contains(pt): return None
        for i, x in enumerate(tb.edges(t["cw"], r.left(), r.width())[1:-1], 1):
            if abs(pt.x() - x) <= tol: return ("v", i)
        for i, y in enumerate(tb.edges(t["rh"], r.top(), r.height())[1:-1], 1):
            if abs(pt.y() - y) <= tol: return ("h", i)
        return None

    def _cell_at(self, a, pt):
        r = table_rect(a)
        return tb.cell_at(a.table, r.left(), r.top(), r.width(), r.height(), pt.x(), pt.y())

    def _table_press(self, pt, mods) -> bool:
        a = self._sel
        if not (a and a.kind == "table" and a.table and not a.locked and a.selected):
            self._tsel = None; return False
        if not table_rect(a).adjusted(5, 5, -5, -5).contains(pt):   # borde: mover o cambiar el tamaño
            self._tsel = None; return False
        ln = self._line_at(a, pt)
        if ln:
            self._snap()
            self._tline = (a, ln[0], ln[1], QPointF(pt), list(a.table["cw" if ln[0] == "v" else "rh"]))
            return True
        rc = self._cell_at(a, pt)
        if not rc: return False
        s = self._tsel_of(a)
        if mods & Qt.KeyboardModifier.ShiftModifier and s: s[3], s[4] = rc
        else: self._tsel = [a, rc[0], rc[1], rc[0], rc[1]]
        self._tdrag = True
        self._scope_msg(a); self.update()
        return True

    def _table_drag(self, pt) -> bool:
        if self._tline:
            a, axis, i, p0, orig = self._tline
            r = table_rect(a)
            a.table["cw" if axis == "v" else "rh"] = list(orig)
            d = (pt.x() - p0.x()) / max(r.width(), 1) if axis == "v" else (pt.y() - p0.y()) / max(r.height(), 1)
            tb.resize_line(a.table, axis, i, d)
            self._redraw(); return True
        if self._tdrag and self._tsel:
            rc = self._cell_at(self._tsel[0], pt)
            if rc and (self._tsel[3], self._tsel[4]) != rc:
                self._tsel[3], self._tsel[4] = rc; self._scope_msg(self._tsel[0]); self.update()
            return True
        return False

    def _table_release(self) -> bool:
        if self._tline:
            self._tline = None; self._commit(); return True
        if self._tdrag:
            self._tdrag = False; return True
        return False

    def _table_hover(self, pt) -> bool:
        a = self._sel
        if not (a and a.kind == "table" and a.selected and a.table): return False
        ln = self._line_at(a, pt)
        if not ln: return False
        self.setCursor(Qt.CursorShape.SplitHCursor if ln[0] == "v" else Qt.CursorShape.SplitVCursor)
        return True

    def _paint_tsel(self, p):
        s = self._tsel
        if not s: return
        a = s[0]
        if not self._tsel_of(a): return
        r = table_rect(a); t = a.table
        xs, ys = tb.edges(t["cw"], r.left(), r.width()), tb.edges(t["rh"], r.top(), r.height())
        r0, r1, c0, c1 = min(s[1], s[3]), max(s[1], s[3]), min(s[2], s[4]), max(s[2], s[4])
        rc = QRectF(xs[c0], ys[r0], xs[c1 + 1] - xs[c0], ys[r1 + 1] - ys[r0])
        acc = QColor(C["accent"]); fill = QColor(acc); fill.setAlpha(45)
        p.fillRect(rc, fill); p.setPen(QPen(acc, 2)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRect(rc)

    # ── escribir en una celda ──
    def _table_edit_at(self, a, pt) -> bool:
        rc = self._cell_at(a, pt)
        if not rc: return False
        self._cell_edit(a, *rc); return True

    def _cell_edit(self, a, r, c):
        self._cell_close()
        t = a.table; tr = table_rect(a)
        xs, ys = tb.edges(t["cw"], tr.left(), tr.width()), tb.edges(t["rh"], tr.top(), tr.height())
        spec = tb.font_of(t, r, c)
        ed = CellEdit(self)
        ed.setFont(qfont(spec, Ann.SCALE)); ed.setPlainText(tb.cell(t, r, c).get("text", ""))
        ed.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        ed.setStyleSheet(f"QPlainTextEdit{{background:rgba(255,255,255,235);color:#000;border:2px solid {C['accent']};padding:0;}}")
        ed.setGeometry(int(xs[c]), int(ys[r]), max(40, int(xs[c + 1] - xs[c])), max(int(ys[r + 1] - ys[r]), ed.fontMetrics().height() + 8))
        ed.move.connect(lambda step: self._cell_step(step))
        ed.done.connect(self._cell_close)
        self._tedit = (ed, a, r, c)
        self._tsel = [a, r, c, r, c]
        ed.show(); ed.setFocus(); ed.moveCursor(ed.textCursor().MoveOperation.End)
        self._redraw()

    def _cell_commit(self):
        if not self._tedit: return
        ed, a, r, c = self._tedit
        try: txt = ed.toPlainText()
        except RuntimeError: return
        if txt != tb.cell(a.table, r, c).get("text", ""):
            self._snap(); tb.set_cell(a.table, r, c, text=txt); self._commit()

    def _cell_close(self):
        if not self._tedit: return
        self._cell_commit()
        ed, self._tedit = self._tedit[0], None          # soltar antes: setParent quita el foco y reentra por focusOut
        try: ed.setParent(None); ed.deleteLater()
        except RuntimeError: pass
        self._redraw()

    def _cell_step(self, step):
        if not self._tedit: return
        _, a, r, c = self._tedit
        t = a.table
        i = r * t["cols"] + c + step
        if i >= t["rows"] * t["cols"]:                    # Tab en la última celda: fila nueva (como en Word)
            self._cell_commit(); self._snap(); tb.insert_row(t, t["rows"]); self._commit()
        i = max(0, min(i, t["rows"] * t["cols"] - 1))
        self._cell_close()
        self._cell_edit(a, i // t["cols"], i % t["cols"])

    def _table_key(self, ev) -> bool:
        """Teclas con celdas elegidas: Supr vacía su texto, Intro/F2 escribe, Tab pasa de celda."""
        a = self._sel
        s = self._tsel_of(a) if a and a.kind == "table" else None
        if not s or self._tedit: return False
        k = ev.key()
        if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._snap()
            for r, c in tb.cells_in(a.table, *s[1:]): tb.set_cell(a.table, r, c, text="")
            self._redraw(); self._commit(); return True
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            self._cell_edit(a, s[1], s[2]); return True
        if k in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            t = a.table; i = s[1] * t["cols"] + s[2] + (-1 if k == Qt.Key.Key_Backtab else 1)
            i = max(0, min(i, t["rows"] * t["cols"] - 1))
            self._tsel = [a, i // t["cols"], i % t["cols"], i // t["cols"], i % t["cols"]]
            self.update(); return True
        if k == Qt.Key.Key_Escape:
            self._tsel = None; self.update(); return True
        return False

    # ── formato ──
    def _table_change(self, a, fn):
        self._snap(); fn(a.table); self._redraw(); self._commit(); self.update()
        if self._sel is a and hasattr(self.window(), "toolbox"): self.window().toolbox.show_format(a)

    def table_format(self, a, f):
        """Barra de formato con una tabla: bote = relleno (tabla o celdas), lápiz y grosor = bordes visibles."""
        what = f.get("what")
        cells = self._scope(a)
        t = a.table
        if what == "fill":
            fill = f["fill"].name() if f["fill"] else None
            if cells is None: t["fill"] = fill
            else:
                for r, c in cells: tb.set_cell(t, r, c, fill=fill)
        elif what == "stroke": tb.restyle_borders(t, color=f["stroke"].name())
        elif what == "width": tb.restyle_borders(t, width=f["width"])
        elif what == "opacity": a.opacity = f["opacity"]
        self._scope_msg(a)

    def _cells_or_all(self, a):
        cells = self._scope(a)
        return cells if cells is not None else list(tb.cells_in(a.table, 0, 0, a.table["rows"] - 1, a.table["cols"] - 1))

    def _set_cells(self, a, **kw):
        def fn(t):
            for r, c in self._cells_or_all(a): tb.set_cell(t, r, c, **kw)
        self._table_change(a, fn)

    def _toggle_cells(self, a, key):
        on = not all(tb.font_of(a.table, r, c)[key] for r, c in self._cells_or_all(a))
        self._set_cells(a, **{key: on})

    def _cell_size(self, a):
        r, c = self._cells_or_all(a)[0]
        v, ok = QInputDialog.getInt(self, T("Tamaño de letra"), T("Puntos:"), int(tb.font_of(a.table, r, c)["size"]), 4, 72)
        if ok: self._set_cells(a, size=v)

    def _cell_color(self, a, auto=False):
        if auto:
            def fn(t):
                for r, c in self._cells_or_all(a): t["cells"].get(tb.key(r, c), {}).pop("color", None)
            self._table_change(a, fn); return
        from dialogs.color_picker import pick_color
        col = pick_color(self, QColor("#000000"), title=T("Color de letra"))
        if col is not None: self._set_cells(a, color=col.name())

    def _cell_fill(self, a, none=False):
        if none: self._set_cells(a, fill=None); return
        from dialogs.color_picker import pick_color
        col = pick_color(self, QColor("#fff2cc"), title=T("Relleno de celdas"))
        if col is not None: self._set_cells(a, fill=col.name())

    def _reset_cells(self, a):
        def fn(t):
            for r, c in self._cells_or_all(a): tb.reset_cell(t, r, c)
        self._table_change(a, fn)

    def _borders(self, a, group):
        w = self.p_width if self.p_width > 0 else 0.75
        self._table_change(a, lambda t: tb.set_borders(t, group, self.p_stroke.name(), w))

    def _rowcol(self, a, op):
        s = self._tsel_of(a)
        r, c = (s[1], s[2]) if s else (a.table["rows"] - 1, a.table["cols"] - 1)
        fn = {"row_above": lambda t: tb.insert_row(t, r), "row_below": lambda t: tb.insert_row(t, r + 1),
              "col_left": lambda t: tb.insert_col(t, c), "col_right": lambda t: tb.insert_col(t, c + 1),
              "del_row": lambda t: tb.delete_row(t, r), "del_col": lambda t: tb.delete_col(t, c)}[op]
        self._tsel = None
        self._table_change(a, fn)

    def _table_menu(self, menu, a) -> dict:
        """Opciones de la tabla en el menú del clic derecho."""
        acts, t = {}, a.table
        s = self._tsel_of(a)
        scope = T("celdas elegidas") if s else T("toda la tabla")
        if s: acts[menu.addAction(get_icon("text"), T("Escribir en la celda"))] = lambda: self._cell_edit(a, s[1], s[2])
        m = menu.addMenu(get_icon("table"), T("Filas y columnas"))
        for key, label in (("row_above", "Insertar fila arriba"), ("row_below", "Insertar fila abajo"),
                           ("col_left", "Insertar columna a la izquierda"), ("col_right", "Insertar columna a la derecha"),
                           ("del_row", "Eliminar fila"), ("del_col", "Eliminar columna")):
            if key == "del_row": m.addSeparator()
            act = m.addAction(T(label)); acts[act] = lambda k=key: self._rowcol(a, k)
            if key == "del_row": act.setEnabled(t["rows"] > 1)
            if key == "del_col": act.setEnabled(t["cols"] > 1)
        m = menu.addMenu(get_icon("rect"), T("Bordes"))
        for g, label in (("all", "Todos"), ("outer", "Exteriores"), ("inner", "Interiores"), ("h", "Solo horizontales"),
                         ("v", "Solo verticales"), ("none", "Ninguno")):
            acts[m.addAction(T(label))] = lambda g=g: self._borders(a, g)
        m.addSeparator(); m.addAction(T("(color y grosor: lápiz y grosor de la barra de formato)")).setEnabled(False)
        m = menu.addMenu(get_icon("format"), T("Estilo de tabla"))
        for k, label in tb.STYLE_NAMES.items():
            acts[m.addAction(T(label))] = lambda k=k: self._table_change(a, lambda tt: tb.apply_style(tt, k))
        m.addSeparator()
        ah = m.addAction(T("Encabezado (primera fila)")); ah.setCheckable(True); ah.setChecked(bool(t.get("header")))
        acts[ah] = lambda: self._table_change(a, lambda tt: tt.update(header=not tt.get("header")))
        ab = m.addAction(T("Filas alternas")); ab.setCheckable(True); ab.setChecked(bool(t.get("bands")))
        acts[ab] = lambda: self._table_change(a, lambda tt: tt.update(bands=not tt.get("bands")))
        m = menu.addMenu(get_icon("text"), Tf("Texto ({0})", scope))
        acts[m.addAction(T("Negrita"))] = lambda: self._toggle_cells(a, "bold")
        acts[m.addAction(T("Cursiva"))] = lambda: self._toggle_cells(a, "italic")
        m.addSeparator()
        for al, label in (("left", "Alinear a la izquierda"), ("center", "Centrar"), ("right", "Alinear a la derecha")):
            acts[m.addAction(T(label))] = lambda al=al: self._set_cells(a, align=al)
        m.addSeparator()
        acts[m.addAction(T("Tamaño de letra…"))] = lambda: self._cell_size(a)
        acts[m.addAction(T("Color de letra…"))] = lambda: self._cell_color(a)
        acts[m.addAction(T("Color de letra automático"))] = lambda: self._cell_color(a, auto=True)
        m = menu.addMenu(get_icon("fill"), Tf("Relleno ({0})", scope))
        acts[m.addAction(T("Color…"))] = lambda: self._cell_fill(a)
        acts[m.addAction(T("Sin relleno"))] = lambda: self._cell_fill(a, none=True)
        acts[menu.addAction(get_icon("undo"), Tf("Restablecer formato ({0})", scope))] = lambda: self._reset_cells(a)
        menu.addSeparator()
        return acts
