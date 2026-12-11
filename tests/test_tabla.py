# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Tabla editable: reglas de color, estructura, edición en el lienzo, formato y guardado en PDF."""
import pymupdf
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor

from core import table as tb


def test_prioridad_de_relleno_y_letra_automatica():
    t = tb.new_table(4, 2, "bands")
    t["fill"] = "#ffffff"
    assert tb.fill_of(t, 0, 0) == t["header_fill"]                     # encabezado
    assert tb.fill_of(t, 2, 0) == t["band_fill"] and tb.fill_of(t, 1, 0) == "#ffffff"   # bandas sobre el fondo
    tb.set_cell(t, 2, 0, fill="#000080")
    assert tb.fill_of(t, 2, 0) == "#000080" and tb.text_color_of(t, 2, 0) == "#ffffff"   # celda gana; letra blanca
    tb.set_cell(t, 1, 1, fill=None)
    assert tb.fill_of(t, 1, 1) is None                                 # «sin relleno» a propósito
    tb.set_cell(t, 2, 0, text="x"); tb.reset_cell(t, 2, 0)
    assert tb.fill_of(t, 2, 0) == t["band_fill"] and tb.cell(t, 2, 0)["text"] == "x"


def test_filas_columnas_y_bordes():
    t = tb.new_table(2, 2, "simple")
    tb.set_cell(t, 1, 1, text="b")
    tb.insert_row(t, 0); tb.insert_col(t, 0)
    assert (t["rows"], t["cols"]) == (3, 3) and tb.cell(t, 2, 2)["text"] == "b"
    assert abs(sum(t["rh"]) - 1) < 1e-9 and abs(sum(t["cw"]) - 1) < 1e-9
    tb.delete_row(t, 0); tb.delete_col(t, 0)
    assert tb.cell(t, 1, 1)["text"] == "b"
    tb.set_borders(t, "h", "#ff0000", 1)
    assert t["borders"]["h"]["width"] == 1 and t["borders"]["v"]["width"] == 0
    tb.set_borders(t, "none")
    assert not tb.visible_borders(t)
    tb.restyle_borders(t, width=2)                                     # sin bordes visibles: el lápiz los vuelve a poner
    assert tb.visible_borders(t) == ["outer", "h", "v"]
    tb.resize_line(t, "v", 1, 0.9)
    assert t["cw"][1] >= 0.03                                          # una columna nunca desaparece


def _ventana(tmp_path):
    from ui.main_window import MainWindow
    p = str(tmp_path / "t.pdf"); d = pymupdf.open(); d.new_page(); d.save(p); d.close()
    w = MainWindow(); w._open_path(p)
    return w, w._viewer.canvases[0], p


def test_tabla_en_el_lienzo_celdas_formato_y_guardado(qapp, tmp_path):
    w, cv, p = _ventana(tmp_path)
    a = cv.make_table(QPointF(40, 40), QPointF(340, 160), rows=3, cols=2, style="header")
    cv.anns.append(a); cv._setsel(a); cv._commit()
    cv._table_press(QPointF(250, 140), Qt.KeyboardModifier.NoModifier)
    assert cv._tsel[1:3] == [2, 1]
    cv._cell_edit(a, 1, 0); cv._tedit[0].setPlainText("Nombre"); cv._cell_step(1)   # Tab: siguiente celda
    assert tb.cell(a.table, 1, 0)["text"] == "Nombre" and cv._tedit[2:] == (1, 1)
    cv._cell_close()
    cv._tsel = [a, 2, 0, 2, 1]
    cv.table_format(a, {"what": "fill", "fill": QColor("#ffff00"), "stroke": QColor("#000"), "width": 1, "opacity": 1})
    assert tb.fill_of(a.table, 2, 1) == "#ffff00" and tb.fill_of(a.table, 1, 1) is None
    assert "2" in w.statusBar().currentMessage()
    cv.grab()
    out = str(tmp_path / "g.pdf"); w._viewer.save(out)
    d = pymupdf.open(out)
    texts = [an.info.get("content") for an in d[0].annots() if an.type[0] == pymupdf.PDF_ANNOT_FREE_TEXT]
    assert "Nombre" in texts                                           # texto real en el PDF
    d.close()
    w2, cv2, _ = _ventana(tmp_path / "..")
    w2._open_path(out)
    t2 = [x for x in w2._viewer.canvases[0].anns if x.kind == "table"]
    assert len(t2) == 1 and tb.cell(t2[0].table, 1, 0)["text"] == "Nombre"   # sigue siendo editable al reabrir
    assert len(w2._viewer.canvases[0].anns) == 1                       # las partes no se duplican


def test_tabla_manipulada_en_el_pdf_no_cuelga():
    from models.annotation import Ann
    a = Ann("table", x1=0, y1=0, x2=100, y2=50,
            table={"rows": 100000, "cols": 100000, "cw": [1], "rh": [float("nan")], "size": "x",
                   "borders": {"h": "roto"}, "cells": {"a,b": {"text": 1}, "1,1": {"text": "ok", "size": 999}}})
    t = a.table
    assert t["rows"] == tb.MAX_ROWS and t["cols"] == tb.MAX_COLS
    assert abs(sum(t["cw"]) - 1) < 1e-9 and abs(sum(t["rh"]) - 1) < 1e-9
    assert tb.cell(t, 1, 1) == {"text": "ok", "size": 72.0} and t["borders"]["h"]["width"] == 0.75
    assert Ann("table", table="basura").table["rows"] == 1                   # irrecuperable: tabla vacía de 1 × 1
