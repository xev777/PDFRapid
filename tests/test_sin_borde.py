# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Como en un programa de dibujo: cualquier figura puede ir sin relleno y sin borde."""
import pymupdf
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from core import ann_store
from models.annotation import Ann


def test_figura_sin_borde_se_guarda_sin_contorno():
    d = pymupdf.open(); pg = d.new_page()
    a = {"kind": "rect", "x1": 50, "y1": 50, "x2": 200, "y2": 120, "stroke": "#ff0000", "fill": "#00ff00",
         "stroke_width": 0, "opacity": 1.0}
    annot = ann_store._add_native(pg, a)
    assert annot.border.get("width", 0) == 0 and not annot.colors.get("stroke")
    assert annot.colors.get("fill")                                    # el relleno sigue
    line = ann_store._add_native(pg, {"kind": "line", "x1": 10, "y1": 10, "x2": 90, "y2": 10,
                                      "stroke": "#000000", "stroke_width": 0, "opacity": 1.0})
    assert line.border["width"] == 0.5                                 # una línea sin grosor sería invisible


def test_pluma_sin_borde_en_pantalla(qapp):
    from ui.canvas_draw import DrawMixin
    rect = Ann("rect", x1=0, y1=0, x2=10, y2=10, stroke="#ff0000", stroke_width=0)
    line = Ann("line", x1=0, y1=0, x2=10, y2=10, stroke="#ff0000", stroke_width=0)
    assert DrawMixin._pen(None, rect, 1.0).style() == Qt.PenStyle.NoPen
    assert DrawMixin._pen(None, line, 1.0).widthF() == 0.5


def test_controles_ofrecen_sin_borde(qapp):
    from dialogs.props_dialog import PropsDialog
    from dialogs.text_dialog import TextDialog
    dlg = PropsDialog(Ann("circle", x1=0, y1=0, x2=50, y2=50, stroke_width=0))
    try:
        assert dlg.s_w.minimum() == 0 and dlg.s_w.text() == dlg.s_w.specialValueText() != ""
    finally:
        dlg.deleteLater()
    t = TextDialog(None, box=True)
    try:
        assert t.result_bw == 0 and t.sbw.specialValueText() != ""
    finally:
        t.deleteLater()
