# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Panel de páginas: insertar PDF o imagen soltándolos, mover páginas arrastrando, tamaño y menú Vista."""
import pymupdf
from PyQt6.QtCore import QPointF, QPoint
from PyQt6.QtGui import QImage, QColor

from core import pages


def _pdf(path, n, label):
    d = pymupdf.open()
    for i in range(n):
        d.new_page().insert_text((72, 72), f"{label}{i + 1}")
    d.save(str(path)); d.close()
    return str(path)


def _texts(doc):
    return [doc[i].get_text().strip() for i in range(len(doc))]


def test_orden_al_mover():
    assert pages.moved_order(5, [3], 0) == [3, 0, 1, 2, 4]
    assert pages.moved_order(5, [0, 1], 5) == [2, 3, 4, 0, 1]
    assert pages.moved_order(5, [1, 3], 3) == [0, 2, 1, 3, 4]


def test_insertar_y_mover_con_objetos_y_deshacer(qapp, tmp_path):
    from ui.main_window import MainWindow
    from models.annotation import Ann
    a = _pdf(tmp_path / "a.pdf", 3, "A"); b = _pdf(tmp_path / "b.pdf", 2, "B")
    img = str(tmp_path / "f.png"); q = QImage(80, 40, QImage.Format.Format_RGB32); q.fill(QColor("red")); q.save(img)
    w = MainWindow(); w._open_path(a); v = w._viewer
    cv = v.canvases[1]; cv.ensure_loaded()
    cv.anns.append(Ann("rect", x1=10, y1=10, x2=60, y2=60)); cv._commit()
    w._insert_files([b], 1)                                         # entre la 1 y la 2
    assert _texts(v.doc) == ["A1", "B1", "B2", "A2", "A3"]
    assert len(v.canvases[3].anns) == 1                             # el objeto sigue con su página
    assert w.thumbs.lst.count() == 5 and w.thumbs.selected_indices() == [1, 2]
    w._insert_files([img], 5)                                       # imagen al final: página apaisada
    assert len(v.doc) == 6 and v.doc[5].rect.width > v.doc[5].rect.height and v.doc[5].get_images()
    w._move_pages([0], 6)                                           # la primera al final
    assert _texts(v.doc)[:5] == ["B1", "B2", "A2", "A3", ""] and _texts(v.doc)[5] == "A1"
    v.undo(); v.undo()
    assert _texts(v.doc) == ["A1", "B1", "B2", "A2", "A3"]
    v.undo()
    assert _texts(v.doc) == ["A1", "A2", "A3"] and len(v.canvases[1].anns) == 1
    v.redo()
    assert len(v.doc) == 5
    out = str(tmp_path / "g.pdf"); v.save(out)
    d = pymupdf.open(out); assert _texts(d) == ["A1", "B1", "B2", "A2", "A3"]; d.close()


def test_posicion_de_la_linea_y_zoom(qapp, tmp_path):
    from ui.main_window import MainWindow
    w = MainWindow(); w._open_path(_pdf(tmp_path / "a.pdf", 4, "A")); w.resize(1200, 800); w.show(); qapp.processEvents()
    lst = w.thumbs.lst
    r0 = lst.visualItemRect(lst.item(0)); r1 = lst.visualItemRect(lst.item(1))
    assert lst.drop_index(QPoint(r0.center().x(), r0.top() + 2)) == 0
    assert lst.drop_index(QPoint(r1.center().x(), r1.bottom() - 2)) == 2
    old = w.thumbs.thumb_width(); w.thumbs.zoom_step(-1)
    assert w.thumbs.thumb_width() < old
    w.thumbs.set_thumb_width(10_000)                                # nunca más ancho que el panel
    assert w.thumbs.thumb_width() <= lst.viewport().width()
    assert w.thumbs.maximumWidth() <= w.width() * 0.4 + 1
    w._panel_acts["toc"].trigger(); assert w._dock_toc.isVisible()  # Vista: casilla de Marcadores
    w._panel_acts["thumbs"].setChecked(False); assert not w.thumbs.isVisible()
    w.reset_panels(); assert w.thumbs.isVisible() and not w._dock_toc.isVisible()
    assert w.tabs.tabBar().isHidden()                               # Operaciones entre PDFs ya no es pestaña
    w.open_merge(); assert w._merge_tab.isWindow() and w._merge_tab.isVisible()
    w._merge_tab.close(); w.hide()


def test_casos_limite_y_permisos(qapp, tmp_path):
    from ui.main_window import MainWindow
    assert pages.moved_order(4, [], 2) == [0, 1, 2, 3]
    assert pages.moved_order(4, [1, 2], 2) == [0, 1, 2, 3]                 # soltar dentro de la selección: igual
    assert pages.moved_order(4, [0], 4) == [1, 2, 3, 0]
    w = MainWindow()
    w._insert_files([str(tmp_path / "x.png")], 0)                         # sin documento: solo avisa
    assert "Abre un PDF" in w.statusBar().currentMessage()
    a = _pdf(tmp_path / "a.pdf", 2, "A")
    w._open_path(a); v = w._viewer
    v.MAX_DOC_UNDO_BYTES = 1                                               # recorte de la pila con varias fotos
    w._move_pages([0], 2); w._move_pages([0], 2)
    assert v.dirty and len(v._undo) == 1 and _texts(v.doc) == ["A1", "A2"]
    # PDF cifrado que permite anotar pero no imprimir: la restricción sigue después de reordenar
    enc = str(tmp_path / "e.pdf"); d = pymupdf.open(a)
    d.save(enc, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="dueño", user_pw="",
           permissions=pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_ASSEMBLE | pymupdf.PDF_PERM_MODIFY)
    d.close()
    w._open_path(enc); v = w._viewer
    assert not v.allows(pymupdf.PDF_PERM_PRINT)
    w._move_pages([0], 2)
    assert _texts(v.doc) == ["A2", "A1"] and not v.allows(pymupdf.PDF_PERM_PRINT) and not v.readonly
    v.dirty = True; v.autosave()                                           # cifrado y reordenado: no deja copia


def test_soltar_sobre_la_pagina(qapp, tmp_path):
    from ui.main_window import MainWindow
    a = _pdf(tmp_path / "a.pdf", 3, "A"); b = _pdf(tmp_path / "b.pdf", 1, "B")
    w = MainWindow(); w._open_path(a); v = w._viewer
    assert w.thumbs.lst.viewport().acceptDrops()                    # la lista recibe lo soltado (no pasa a la ventana)
    w._drop_menu([b], 1, None, choice="before")
    assert _texts(v.doc) == ["A1", "B1", "A2", "A3"]
    w._drop_menu([b], 3, None, choice="after")
    assert _texts(v.doc) == ["A1", "B1", "A2", "A3", "B1"]
    w._drop_menu([b], 0, None, choice="open")
    assert w.doc_tabs.count() == 2
