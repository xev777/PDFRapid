# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Texto del documento sin espacios de más, tamaño de la firma con la rueda y botones de color tipo graficador."""
import pymupdf
from PyQt6.QtGui import QColor


def test_editar_texto_no_separa_las_letras(qapp, tmp_path):
    from ui.main_window import MainWindow
    p = str(tmp_path / "t.pdf"); d = pymupdf.open()
    d.new_page().insert_text((72, 72), "No.: 21912269 total", fontsize=11); d.save(p); d.close()
    w = MainWindow(); w._open_path(p)
    cv = w._viewer.canvases[0]; cv._load_text()
    assert any(sp["text"] == "No.: 21912269 total" for sp in cv._spans)


def test_rueda_cambia_el_tamano_de_la_firma_con_limites(qapp):
    from ui.canvas import PageCanvas
    cb = lambda *a: None
    try:
        PageCanvas.pick_box = (cb, (200.0, 70.0))
        PageCanvas.resize_pick(1)
        assert abs(PageCanvas.pick_box[1][0] - 220) < 0.01
        for _ in range(60): PageCanvas.resize_pick(-1)
        assert abs(PageCanvas.pick_box[1][0] - 200 * PageCanvas.PICK_MIN) < 0.01
        for _ in range(60): PageCanvas.resize_pick(1)
        assert abs(PageCanvas.pick_box[1][1] - 70 * PageCanvas.PICK_MAX) < 0.01
    finally:
        PageCanvas.pick_box = None


def test_tamanos_mas_pequenos_de_firma():
    from core import signing
    assert min(signing.SIZES) < 0.75 and len(signing.SIZES) >= 6


def test_botones_de_color_con_icono(qapp):
    from ui.icons import swatch_icon
    from utils.eyedropper import CPBtn
    for k in ("fill", "stroke", "text", "nofill", "noline"):
        assert not swatch_icon(k, QColor("#2e7d32")).isNull()
    b = CPBtn(QColor(255, 255, 255, 0), True, label="Relleno", kind="fill")
    assert b.text() == "" and not b.icon().isNull()                  # ya no dice «Ninguno»
    b.set(QColor("#1565c0")); assert "#1565C0" in b.toolTip()


def test_objeto_invisible_se_marca_y_avisa(qapp, tmp_path):
    from models.annotation import Ann
    from ui.main_window import MainWindow
    from ui.canvas import PageCanvas
    p = str(tmp_path / "d.pdf"); d = pymupdf.open(); d.new_page(); d.save(p); d.close()
    w = MainWindow(); w._open_path(p)
    cv = w._viewer.canvases[0]
    a = Ann("rect", x1=10, y1=10, x2=90, y2=60, stroke="#000000", fill=None, stroke_width=0)
    assert a.invisible and not Ann("line", x1=0, y1=0, x2=9, y2=9, stroke_width=0).invisible
    cv.anns.append(a); cv._setsel(a)
    assert "invisible" in w.statusBar().currentMessage().lower()
    assert PageCanvas.invisible_guides
    cv.grab()                                                          # dibuja el contorno guía sin errores


def test_lapiz_transparente_quita_el_borde_solo_en_figuras(qapp):
    from ui.sidebar import ToolsBar as Toolbox
    from core.constants import T_LINE, T_RECT
    tb = Toolbox()
    tb.activate(T_RECT); tb.c_stroke.set(QColor(255, 255, 255, 0))
    assert tb.sp_width.value() == 0 and tb.c_stroke.color.alpha() == 0
    tb.c_stroke.set(QColor("#123456"))
    assert tb.sp_width.value() > 0
    tb.activate(T_LINE)
    assert not tb.b_noline.isEnabled()
