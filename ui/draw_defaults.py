# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Valores por defecto para anotaciones nuevas.

Reemplaza al antiguo panel lateral de propiedades: ya no hay un panel visible
para fijar el estilo de dibujo, así que los objetos nuevos se crean con estos
valores fijos y razonables. Para cambiar el estilo de un objeto ya creado se
usa el menú contextual (clic derecho → "Formato del objeto…"), que edita la
anotación directamente sin depender de este objeto.
"""
import json

from PyQt6.QtGui import QColor
from ui.styles import C


class DrawDefaults:
    stroke_color = QColor(C['accent'])
    fill_color = None
    line_width = 1.5
    opacity = 1.0
    stroke_style = "solid"
    font_name = "Segoe UI"
    font_size = 12
    text_color = QColor("#111111")

    on_select = None            # la barra de formato muestra el estilo del objeto seleccionado

    def load(self, ann):
        if self.on_select: self.on_select(ann)

    # ── estilo para lo nuevo (clic derecho → «Usar este estilo para lo nuevo»), recordado entre sesiones
    _KEYS = ("stroke_color", "fill_color", "line_width", "opacity", "stroke_style", "font_name", "font_size", "text_color")

    def from_ann(self, ann):
        self.stroke_color = QColor(ann.stroke)
        self.fill_color = QColor(ann.fill) if ann.fill else None
        self.line_width = ann.stroke_width
        self.opacity = ann.opacity
        self.stroke_style = ann.stroke_style
        self.font_name, self.font_size, self.text_color = ann.font_name, ann.font_size, QColor(ann.text_color)
        self.save()

    def _dump(self):
        out = {}
        for k in self._KEYS:
            v = getattr(self, k)
            out[k] = v.name() if isinstance(v, QColor) else v
        return out

    def save(self):
        from core.portable import qsettings
        qsettings("PDFManager").setValue("draw_style", json.dumps(self._dump()))

    def restore(self):
        """Carga el estilo guardado (si lo hay). Valores dañados se ignoran."""
        from core.portable import qsettings
        try:
            d = json.loads(qsettings("PDFManager").value("draw_style", "") or "{}")
        except (ValueError, TypeError):
            return
        for k in self._KEYS:
            if k not in d: continue
            v = d[k]
            if k in ("stroke_color", "text_color"):
                if QColor(v).isValid(): setattr(self, k, QColor(v))
            elif k == "fill_color":
                self.fill_color = QColor(v) if v and QColor(v).isValid() else None
            elif k in ("line_width", "opacity", "font_size") and isinstance(v, (int, float)):
                setattr(self, k, v)
            elif k in ("stroke_style", "font_name") and isinstance(v, str):
                setattr(self, k, v)

    def reset(self):
        """Vuelve a los valores de fábrica y olvida el estilo guardado."""
        from core.portable import qsettings
        for k in self._KEYS:
            self.__dict__.pop(k, None)
        qsettings("PDFManager").remove("draw_style")
