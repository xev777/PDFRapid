# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Panel de miniaturas de páginas: ir, elegir, mover arrastrando, soltar PDF o imágenes para insertarlos
y Ctrl+rueda para el tamaño (con el panel ancho se acomodan en varias columnas)."""
from core.i18n import T, Tf
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QAbstractItemView, QMenu, QDialog,
                             QGroupBox, QGridLayout, QSpinBox, QLineEdit, QDialogButtonBox)
from PyQt6.QtGui import QIcon, QPixmap, QImage, QPainter, QPen, QColor
from PyQt6.QtCore import pyqtSignal, Qt, QSize, QTimer
import pymupdf
from core.pages import is_insertable
from ui.styles import C, MENU_SS, DIALOG_SS
from ui.icons import get_icon
from utils.helpers import guard
from core.logger import log

RATIO = 1.3                     # alto/ancho de la caja de cada miniatura
MIN_W, DEF_W = 60, 110          # ancho de la miniatura: mínimo y por omisión


def dropped_files(mime) -> list:
    out = [u.toLocalFile() for u in mime.urls() if u.isLocalFile() and not u.host()] if mime.hasUrls() else []
    return [p for p in out if is_insertable(p) and not p.startswith(("//", "\\\\"))]   # sin rutas de red (UNC)


class ThumbList(QListWidget):
    """Lista de miniaturas que acepta arrastrar: páginas propias (mover) y archivos (insertar).
    Una línea azul marca dónde quedarán."""
    files_dropped = pyqtSignal(list, int)
    pages_moved = pyqtSignal(list, int)
    zoom = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self._drop = None
        self.setAcceptDrops(True); self.viewport().setAcceptDrops(True); self.setDragEnabled(True)   # el área de la lista también
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDropIndicatorShown(False)

    def startDrag(self, actions):
        super().startDrag(Qt.DropAction.CopyAction)       # copiar: la lista no borra nada; el visor reordena

    def _one_col(self) -> bool:
        return self.viewport().width() < 2 * self.gridSize().width()

    def drop_index(self, pos) -> int:
        """Posición de inserción (0…n) para el punto `pos` del área visible."""
        n = self.count()
        if not n: return 0
        it = self.itemAt(pos)
        if it is None:
            it = min((self.item(i) for i in range(n)),
                     key=lambda x: (self.visualItemRect(x).center() - pos).manhattanLength())
        r, i = self.visualItemRect(it), self.row(it)
        before = pos.y() < r.center().y() if self._one_col() else pos.x() < r.center().x()
        return i if before else i + 1

    def _ok(self, ev) -> bool:
        return ev.source() is self or bool(dropped_files(ev.mimeData()))

    def dragEnterEvent(self, ev):
        if self._ok(ev): ev.setDropAction(Qt.DropAction.CopyAction); ev.accept()
        else: ev.ignore()

    def dragMoveEvent(self, ev):
        if not self._ok(ev): ev.ignore(); return
        self._drop = self.drop_index(ev.position().toPoint())
        ev.setDropAction(Qt.DropAction.CopyAction); ev.accept()
        self.viewport().update()

    def dragLeaveEvent(self, ev):
        self._drop = None; self.viewport().update()

    def dropEvent(self, ev):
        at = self.drop_index(ev.position().toPoint())
        self._drop = None; self.viewport().update()
        ev.setDropAction(Qt.DropAction.CopyAction); ev.accept()
        if ev.source() is self:
            rows = sorted(self.row(x) for x in self.selectedItems())
            if rows: QTimer.singleShot(0, lambda: self.pages_moved.emit(rows, at))
        else:
            files = dropped_files(ev.mimeData())
            if files: QTimer.singleShot(0, lambda: self.files_dropped.emit(files, at))   # sin bloquear el arrastre

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom.emit(1 if ev.angleDelta().y() > 0 else -1); ev.accept()
        else:
            super().wheelEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self._drop is None or not self.count(): return
        n = self.count(); i = min(self._drop, n - 1)
        r = self.visualItemRect(self.item(i)); after = self._drop >= n
        p = QPainter(self.viewport()); p.setPen(QPen(QColor(C["accent"]), 3))
        if self._one_col():
            y = r.bottom() + 1 if after else r.top() - 1
            p.drawLine(r.left() + 4, y, r.right() - 4, y)
        else:
            x = r.right() + 1 if after else r.left() - 1
            p.drawLine(x, r.top() + 4, x, r.bottom() - 4)
        p.end()


class Thumbs(QWidget):
    clicked = pyqtSignal(int)
    rotate_pages = pyqtSignal(list, int)
    extract_pages = pyqtSignal(list)
    insert_files = pyqtSignal(list, int)       # archivos soltados y posición
    move_pages = pyqtSignal(list, int)         # páginas arrastradas y posición
    insert_request = pyqtSignal(int)           # menú «Insertar PDF o imagen…» en esa posición
    size_changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(120)
        self.setStyleSheet(f"background:{C['panel']};border-right:1px solid {C['border']};")
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 8, 6, 8); lay.setSpacing(3)

        hdr = QLabel(T("PÁGINAS"))
        hdr.setStyleSheet(f"color:{C['muted']};font-size:10px;font-weight:700;letter-spacing:1px;")
        lay.addWidget(hdr)

        self.lst = ThumbList()
        self.lst.setViewMode(QListWidget.ViewMode.IconMode)    # miniatura centrada, número debajo
        self.lst.setFlow(QListWidget.Flow.LeftToRight)
        self.lst.setWrapping(True)                              # panel ancho: varias columnas
        self.lst.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.lst.setMovement(QListWidget.Movement.Static)
        self.lst.setAcceptDrops(True); self.lst.viewport().setAcceptDrops(True)   # setMovement(Static) los apaga
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.lst.itemClicked.connect(lambda it: self.clicked.emit(self.lst.row(it)))
        self.lst.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.lst.customContextMenuRequested.connect(self._ctx)
        self.lst.verticalScrollBar().valueChanged.connect(self._render_visible)
        self.lst.files_dropped.connect(self.insert_files)
        self.lst.pages_moved.connect(self.move_pages)
        self.lst.zoom.connect(self.zoom_step)
        self._doc = None
        self._done = set()          # filas con miniatura ya generada
        self.overlay = None         # overlay(página, painter, escala): dibuja los objetos de PDFRapid
        self._blank = QIcon()
        self._w = DEF_W
        lay.addWidget(self.lst)

        hint = QLabel(T("Ctrl+clic: múltiple · Shift+clic: rango\nArrastra para mover; suelta un PDF o imagen para "
                        "insertarlo · Ctrl+rueda: tamaño"))
        hint.setStyleSheet(f"color:{C['muted']};font-size:9px;padding:2px 4px;")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self._apply_size(False)

    # ── tamaño de las miniaturas ──
    def _max_w(self) -> int:
        return max(MIN_W, self.lst.viewport().width() - 30)

    def thumb_width(self) -> int: return self._w

    def set_thumb_width(self, w: int, emit=True):
        w = int(max(MIN_W, min(w, self._max_w())))
        if w == self._w: return
        self._w = w; self._apply_size(); self.refresh()
        if emit: self.size_changed.emit(w)

    def zoom_step(self, d: int):
        self.set_thumb_width(round(self._w * (1.15 if d > 0 else 1 / 1.15)))

    def _apply_size(self, reblank=True):
        w, h = self._w, round(self._w * RATIO)
        self.lst.setIconSize(QSize(w, h)); self.lst.setGridSize(QSize(w + 26, h + 26))
        blank = QPixmap(w, h); blank.fill(Qt.GlobalColor.white); self._blank = QIcon(blank)
        if reblank:
            for i in range(self.lst.count()):
                if i not in self._done: self.lst.item(i).setIcon(self._blank)

    @guard
    def load(self, doc):
        """Crea las entradas al instante; las imágenes se generan al hacerse visibles."""
        self.lst.clear(); self._doc = doc; self._done = set()
        for i in range(len(doc)):
            self.lst.addItem(QListWidgetItem(self._blank, str(i + 1)))
        QTimer.singleShot(0, self._render_visible)

    def _visible_rows(self):
        vp = self.lst.viewport().rect().adjusted(0, -400, 0, 400)
        return [i for i in range(self.lst.count()) if self.lst.visualItemRect(self.lst.item(i)).intersects(vp)]

    def _render_visible(self):
        if self._doc is None or self._doc.is_closed or not self.lst.count(): return
        rows = self._visible_rows()[:120] or list(range(min(15, self.lst.count())))   # tope de seguridad
        bw, bh = self._w, self._w * RATIO
        for i in rows:
            if i in self._done: continue
            try:
                r = self._doc[i].rect
                s = min(bw / r.width, bh / r.height)
                pix = self._doc[i].get_pixmap(matrix=pymupdf.Matrix(s, s), alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
                if self.overlay:                     # objetos de PDFRapid (anotaciones) encima de la página
                    p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    self.overlay(i, p, s); p.end()
                self.lst.item(i).setIcon(QIcon(QPixmap.fromImage(img)))
                self._done.add(i)
            except Exception:
                log.exception(f"miniatura p{i}")
        lo, hi = (min(rows), max(rows)) if rows else (0, 0)
        for i in [i for i in self._done if i < lo - 60 or i > hi + 60]:   # liberar lejanas
            self.lst.item(i).setIcon(self._blank); self._done.discard(i)

    def refresh(self):
        """Volver a dibujar las miniaturas visibles (cambiaron los objetos de alguna página o el tamaño)."""
        self._done.clear(); self._render_visible()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._w > self._max_w() and self.lst.viewport().width() > MIN_W:   # el panel se angostó
            self.set_thumb_width(self._max_w(), emit=False)
        QTimer.singleShot(0, self._render_visible)

    def set_current(self, i):
        """Marca la página visible sin emitir `clicked`."""
        if 0 <= i < self.lst.count() and self.lst.currentRow() != i:
            self.lst.blockSignals(True)
            self.lst.setCurrentRow(i)
            self.lst.blockSignals(False)
            self.lst.scrollToItem(self.lst.item(i))

    def select_rows(self, rows):
        self.lst.clearSelection()
        for i in rows:
            if 0 <= i < self.lst.count(): self.lst.item(i).setSelected(True)
        if rows and 0 <= rows[0] < self.lst.count(): self.lst.scrollToItem(self.lst.item(rows[0]))

    def clear(self): self.lst.clear(); self._doc = None; self._done = set()
    def selected_indices(self) -> list: return [self.lst.row(it) for it in self.lst.selectedItems()]

    def _ctx(self, pos):
        sel = self.selected_indices()
        if not sel: return
        menu = QMenu(self); menu.setStyleSheet(MENU_SS); n = len(sel)
        hdr = menu.addAction(Tf("  {0} página{1} seleccionada{2}", n, 's' if n > 1 else '', 's' if n > 1 else ''))
        hdr.setEnabled(False); hdr_f = hdr.font(); hdr_f.setBold(True); hdr.setFont(hdr_f)
        menu.addSeparator()
        rm = menu.addMenu(get_icon("rotate_cw"), T("Rotar página(s)"))
        a90 = rm.addAction(get_icon("rotate_cw"), T("90° derecha"))
        a180 = rm.addAction(get_icon("rotate_cw"), "180°")
        a270 = rm.addAction(get_icon("rotate_ccw"), T("90° izquierda"))
        ains = menu.addAction(get_icon("pdf_doc"), T("Insertar PDF o imagen después…"))
        ains.setToolTip(T("También puedes arrastrar el archivo al panel: la línea azul marca dónde entra."))
        aext = menu.addAction(get_icon("save"), T("Extraer a un PDF nuevo…"))
        aext.setToolTip(T("Guarda solo las páginas seleccionadas (Ctrl+clic: sueltas; Shift+clic: seguidas) en otro archivo."))
        menu.addSeparator()
        arng = menu.addAction(get_icon("range_select"), T("Seleccionar rango…"))
        aall = menu.addAction(get_icon("select_all"), T("Seleccionar todas"))
        ch = menu.exec(self.lst.mapToGlobal(pos))
        if ch == a90: self.rotate_pages.emit(sel, 90)
        elif ch == a180: self.rotate_pages.emit(sel, 180)
        elif ch == a270: self.rotate_pages.emit(sel, 270)
        elif ch == aext: self.extract_pages.emit(sorted(sel))
        elif ch == ains: self.insert_request.emit(max(sel) + 1)
        elif ch == arng: self._range_dlg()
        elif ch == aall: self.lst.selectAll()

    def _range_dlg(self):
        total = self.lst.count()
        if total == 0: return
        dlg = QDialog(self); dlg.setWindowTitle(T("Seleccionar rango")); dlg.setMinimumWidth(300)
        dlg.setStyleSheet(DIALOG_SS)
        lay = QVBoxLayout(dlg); lay.setSpacing(8); lay.setContentsMargins(12, 10, 12, 10)
        lay.addWidget(QLabel(Tf("Documento con {0} páginas.", total)))
        g = QGroupBox(T("RANGO")); gl = QGridLayout(g)
        gl.addWidget(QLabel(T("Desde:")), 0, 0); sf = QSpinBox(); sf.setRange(1, total); sf.setValue(1); gl.addWidget(sf, 0, 1)
        gl.addWidget(QLabel(T("Hasta:")), 1, 0); st = QSpinBox(); st.setRange(1, total); st.setValue(total); gl.addWidget(st, 1, 1)
        lay.addWidget(g)
        g2 = QGroupBox(T("ESPECÍFICAS")); g2l = QVBoxLayout(g2); g2l.addWidget(QLabel(T("Ej: 1,3,5-8")))
        spec = QLineEdit(); spec.setPlaceholderText("1,3,5-8"); g2l.addWidget(spec); lay.addWidget(g2)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(T("Seleccionar")); bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Cancelar"))
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted: return
        s = spec.text().strip()
        if s:
            idxs = set()
            for p in s.split(','):
                p = p.strip()
                if '-' in p:
                    a2, b2 = p.split('-', 1)
                    try: idxs.update(range(int(a2)-1, int(b2)))
                    except ValueError: pass  # rango mal escrito: se ignora
                else:
                    try: idxs.add(int(p)-1)
                    except ValueError: pass  # rango mal escrito: se ignora
            idxs = sorted(x for x in idxs if 0 <= x < total)
        else: idxs = list(range(sf.value()-1, st.value()))
        self.lst.clearSelection()
        for i in idxs:
            if 0 <= i < self.lst.count(): self.lst.item(i).setSelected(True)