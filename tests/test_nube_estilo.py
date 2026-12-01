# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Nube de revisión (herramienta Y) y «Usar este estilo para lo nuevo»."""
import pymupdf
import pytest
from PyQt6.QtCore import QRectF, QSettings
from PyQt6.QtGui import QColor

from core import ann_store
from models.annotation import Ann


@pytest.fixture
def ajustes(tmp_path, monkeypatch):
    """Configuración en un .ini temporal: la prueba no toca la configuración real del usuario."""
    import core.portable
    ini = str(tmp_path / "ajustes.ini")
    monkeypatch.setattr(core.portable, "qsettings", lambda app: QSettings(ini, QSettings.Format.IniFormat))
    return ini


def test_contorno_de_nube():
    from ui.canvas_draw import cloud_path
    r = QRectF(10, 10, 200, 100)
    path = cloud_path(r)
    b = path.boundingRect()
    assert b.contains(r.adjusted(1, 1, -1, -1)) and b.width() > r.width()        # festones hacia fuera
    assert path.elementCount() > 30


@pytest.mark.parametrize("rot", [0, 30])
def test_nube_se_guarda_como_nube_nativa(rot):
    d = pymupdf.open(); pg = d.new_page()
    a = {"kind": "cloud", "x1": 60, "y1": 60, "x2": 260, "y2": 160, "stroke": "#d32f2f", "stroke_width": 1.5,
         "opacity": 1.0, "rotation": rot}
    annot = ann_store._add_native(pg, a)
    assert annot.border.get("clouds") == 2
    assert d.xref_get_key(annot.xref, "BE")[1].replace(" ", "") == "<</S/C/I2>>"


def test_usar_estilo_para_lo_nuevo(qapp, ajustes):
    from ui.draw_defaults import DrawDefaults
    a = Ann("rect", x1=0, y1=0, x2=50, y2=50, stroke="#123456", fill="#abcdef", stroke_width=0, opacity=0.6,
            stroke_style="dashed")
    pr = DrawDefaults(); pr.from_ann(a)
    nuevo = DrawDefaults(); nuevo.restore()                           # otra sesión: lo recuerda
    assert nuevo.stroke_color.name() == "#123456" and nuevo.fill_color.name() == "#abcdef"
    assert nuevo.line_width == 0 and nuevo.opacity == 0.6 and nuevo.stroke_style == "dashed"
    nuevo.reset()
    otro = DrawDefaults(); otro.restore()
    assert otro.fill_color is None and otro.line_width == DrawDefaults.line_width


def test_estilo_guardado_danado_no_rompe(qapp, ajustes):
    import core.portable
    from ui.draw_defaults import DrawDefaults
    core.portable.qsettings("PDFManager").setValue("draw_style", '{"stroke_color": "no-es-color", "line_width": "x"}')
    pr = DrawDefaults(); pr.restore()
    assert pr.stroke_color == DrawDefaults.stroke_color and pr.line_width == DrawDefaults.line_width


def test_ventana_aplica_el_estilo(qapp, ajustes, tmp_path):
    from ui.main_window import MainWindow
    p = str(tmp_path / "d.pdf"); d = pymupdf.open(); d.new_page(); d.save(p)
    w = MainWindow(); w._open_path(p)
    a = Ann("cloud", x1=0, y1=0, x2=50, y2=50, stroke="#00aa00", stroke_width=3)
    w._style_default(a)
    cv = w._viewer.canvases[0]
    assert cv.p_stroke.name() == "#00aa00" and cv.p_width == 3
    nuevo = cv._make_ann(*(__import__("PyQt6.QtCore", fromlist=["QPointF"]).QPointF(x, x) for x in (10, 90)))
    assert nuevo.stroke == "#00aa00" and nuevo.stroke_width == 3
    w._style_default(None)
    assert cv.p_width == 1.5
