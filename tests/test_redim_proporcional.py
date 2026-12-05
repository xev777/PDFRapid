# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Ctrl + tirador: cambiar el tamaño sin deformar."""
from PyQt6.QtCore import QPointF

from models.annotation import Ann


def test_ctrl_redimensiona_proporcional(qapp):
    from ui.canvas import PageCanvas
    cv = PageCanvas.__new__(PageCanvas)
    for rot in (0, 30):
        a = Ann("rect", x1=100, y1=100, x2=300, y2=200, rotation=rot)
        cv._sel, cv._handle = a, 7
        p0 = a.handles()[7]
        cv._rs0 = (a.x1, a.y1, a.x2, a.y2, [], p0)
        cv._resize_prop(QPointF(p0.x() + 100, p0.y() + 10))
        w, h = a.x2 - a.x1, a.y2 - a.y1
        assert abs(w / h - 2) < 1e-6 and w > 200                     # misma proporción 2:1, más grande
        cv._handle = 4; cv._rs0 = (100, 100, 300, 200, [], a.handles()[4])
        a.x1, a.y1, a.x2, a.y2 = 100, 100, 300, 200
        cv._resize_prop(QPointF(a.handles()[4].x() - 100, a.handles()[4].y()))
        assert abs((a.x2 - a.x1) / (a.y2 - a.y1) - 2) < 1e-6           # un lado también arrastra el otro eje
