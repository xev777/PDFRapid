# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Rellenar y firmar (como en Acrobat): símbolos de un clic (✓, ✗, punto, línea), fecha e iniciales, para
completar documentos que no tienen campos. Parte de PageCanvas (ui/canvas.py)."""
import datetime
from PyQt6.QtWidgets import QInputDialog
from core.i18n import T, lang
from core.settings import AppSettings
from models.annotation import Ann

# clave → (texto del menú, icono)
SYMBOLS = {"check": ("Marca de verificación ✓", "select"), "cross": ("Cruz ✗", "close"), "dot": ("Punto ●", "dot"),
           "line": ("Línea", "line"), "date": ("Fecha de hoy", "text"), "initials": ("Mis iniciales", "signature")}
CHECK = [(0.0, 0.55), (0.38, 0.92), (1.0, 0.08)]     # trazo de la ✓ dentro de su caja (0-1)


def today() -> str:
    return datetime.date.today().strftime("%m/%d/%Y" if lang() == "en" else "%d/%m/%Y")


def initials(parent=None) -> str:
    """Iniciales guardadas, o las del nombre de Preferencias; si no hay, se preguntan una vez y se recuerdan."""
    s = AppSettings()
    ini = s.get_str("initials", "").strip()
    if ini: return ini
    name = s.get_author().strip()
    if name: return "".join(w[0].upper() + "." for w in name.split()[:3])
    ini, ok = QInputDialog.getText(parent, T("Mis iniciales"), T("Escribe tus iniciales (se recordarán):"))
    if ok and ini.strip():
        s.set_str("initials", ini.strip()); return ini.strip()
    return ""


class FillMixin:
    fill_symbol = "check"                   # símbolo elegido en el botón «Rellenar y firmar»

    def _fill_anns(self, pt, sym, box=None, text=None) -> list:
        """Objetos del símbolo `sym` centrados en `pt` (tamaño según el tamaño de letra de la barra de formato),
        o ajustados a `box` (QRectF en píxeles) si se arrastró para elegir el tamaño."""
        s = max(6, self.p_fsize) * self.zoom            # lado de la caja en píxeles
        if box is not None:
            x0, y0, bw, bh = box.left(), box.top(), max(box.width(), 4), max(box.height(), 4)
        else:
            bw = bh = s; x0, y0 = pt.x() - s / 2, pt.y() - s / 2
        color = self.p_fcolor.name()
        w = max(1.2, min(bw, bh) / 9)
        if sym == "check":
            pts = [[x0 + fx * bw, y0 + fy * bh] for fx, fy in CHECK]
            a = Ann("ink", points=pts, stroke=color, stroke_width=w); a.fit_bbox()
            return [a]
        if sym == "cross":                              # un solo objeto: se agranda o achica sin deformarse
            return [Ann("cross", x1=x0, y1=y0, x2=x0 + bw, y2=y0 + bh, stroke=color, stroke_width=w)]
        if sym == "dot":
            if box is None:
                r = s / 4; return [Ann("circle", x1=pt.x() - r, y1=pt.y() - r, x2=pt.x() + r, y2=pt.y() + r,
                                       stroke=color, fill=color, stroke_width=0.5)]
            return [Ann("circle", x1=x0, y1=y0, x2=x0 + bw, y2=y0 + bh, stroke=color, fill=color, stroke_width=0.5)]
        if sym == "line":
            if box is None:
                return [Ann("line", x1=pt.x() - 1.5 * s, y1=pt.y(), x2=pt.x() + 1.5 * s, y2=pt.y(), stroke=color, stroke_width=w)]
            yb = y0 + bh                                 # línea sobre la que se escribe: abajo del recuadro
            return [Ann("line", x1=x0, y1=yb, x2=x0 + bw, y2=yb, stroke=color, stroke_width=max(1.0, self.p_width))]
        if text is None: text = today() if sym == "date" else initials(self.window())
        if not text: return []
        if box is not None:                             # la letra se ajusta a la altura arrastrada
            fs = max(5, min(72, bh / self.zoom * 0.75))
            return [Ann("text", x1=x0, y1=y0, x2=x0 + max(bw, 40), y2=y0 + bh, text=text,
                        font_name=self.p_fname, font_size=round(fs, 1), text_color=color)]
        return [Ann("text", x1=pt.x(), y1=pt.y() + s / 3, x2=pt.x() + 200, y2=pt.y() + s, text=text,
                    font_name=self.p_fname, font_size=self.p_fsize, text_color=color)]

    def _place_fill(self, pt):
        sym = type(self).fill_symbol
        anns = self._fill_anns(pt, sym)
        if not anns: return
        self._snap()
        self.anns.extend(anns)
        self._pick(anns[0])
        self._redraw(); self._commit()
        txt = anns[0].text if anns[0].kind == "text" else None
        self._fill_drag = (pt, sym, anns, txt)          # si se arrastra, el símbolo toma el tamaño del recuadro

    def _drag_fill(self, pt) -> bool:
        """Arrastrar con «Rellenar y firmar»: el símbolo ocupa el recuadro (casillas muy pequeñas o muy grandes)."""
        d = getattr(self, "_fill_drag", None)
        if not d: return False
        p0, sym, old, txt = d
        if abs(pt.x() - p0.x()) < 6 and abs(pt.y() - p0.y()) < 6: return True
        from PyQt6.QtCore import QRectF
        box = QRectF(p0, pt).normalized()
        if sym == "line": box.setHeight(max(box.height(), 1))
        new = self._fill_anns(p0, sym, box, txt)
        if not new: return True
        for a in old:
            if a in self.anns: self.anns.remove(a)
        self.anns.extend(new); self._pick(new[0])
        self._fill_drag = (p0, sym, new, txt); self._fill_moved = True
        self._redraw()
        return True

    def _end_fill_drag(self) -> bool:
        if getattr(self, "_fill_drag", None) is None: return False
        self._fill_drag = None
        if getattr(self, "_fill_moved", False):
            self._fill_moved = False; self._commit()
        return True
