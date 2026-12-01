# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Miniaturas → clic derecho → «Extraer a un PDF nuevo…» (páginas sueltas o seguidas)."""
import pymupdf

from models.annotation import Ann


def _doc(path, n=6):
    d = pymupdf.open()
    for i in range(n):
        d.new_page().insert_text((72, 72), f"pagina {i + 1}")
    d.save(path); d.close()


def test_extrae_paginas_sueltas_con_objetos(qapp, tmp_path):
    from ui.main_window import MainWindow
    src, dst = str(tmp_path / "orig.pdf"), str(tmp_path / "parte.pdf")
    _doc(src)
    w = MainWindow(); w._open_path(src)
    cv = w._viewer.canvases[4]
    cv.anns.append(Ann("rect", x1=10, y1=10, x2=80, y2=60, stroke="#ff0000"))
    w._extract_pages([4, 1], dst, ask_open=False)                     # Ctrl+clic: 2 y 5
    out = pymupdf.open(dst)
    assert [p.get_text().strip() for p in out] == ["pagina 2", "pagina 5"]
    assert len(list(out[1].annots())) == 1                            # el objeto viaja con su página
    out.close()
    assert len(w._viewer.doc) == 6                                    # el original no cambia


def test_no_reemplaza_el_documento_abierto(qapp, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from ui.main_window import MainWindow
    src = str(tmp_path / "orig.pdf"); _doc(src, 3)
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos.append(a))
    w = MainWindow(); w._open_path(src)
    w._extract_pages([0], src, ask_open=False)
    assert avisos and len(pymupdf.open(src)) == 3
