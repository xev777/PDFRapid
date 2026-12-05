# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Tabla editable (objeto «table»): datos, estilos y reglas de color, sin interfaz.

El objeto guarda un diccionario `t`:
  rows, cols            filas y columnas
  cw, rh                ancho de cada columna y alto de cada fila, como fracción del total (suman 1)
  cells                 {"f,c": {...}} solo las celdas con algo propio: text, fill, color, bold, italic, align, size
  fill                  fondo de la tabla (None = transparente)
  header, header_fill   primera fila como encabezado y su color
  bands, band_fill      filas alternas y su color
  borders               {"outer"|"h"|"v": {"color", "width"}}  exteriores, interiores horizontales y verticales
  font, size, color     letra por omisión (color None = automático: negro, o blanco sobre fondos oscuros)

Prioridad del relleno de una celda: color propio de la celda > encabezado > filas alternas > fondo de la tabla.
En la celda, la clave "fill" presente con valor None significa «sin relleno» a propósito; si falta, hereda.
"""
import copy

from PyQt6.QtGui import QColor

GROUPS = ("all", "outer", "inner", "h", "v", "none")       # grupos de bordes del menú (como en Word)

STYLES = {
    "simple": {"header": False, "bands": False, "lines": {"outer": 1.0, "h": 0.75, "v": 0.75}},
    "header": {"header": True, "bands": False, "lines": {"outer": 1.0, "h": 0.75, "v": 0.75}},
    "bands":  {"header": True, "bands": True, "lines": {"outer": 1.0, "h": 0.5, "v": 0.5}},
    "hlines": {"header": True, "bands": False, "lines": {"outer": 0.0, "h": 0.75, "v": 0.0}, "outer_hv": True},
    "none":   {"header": False, "bands": False, "lines": {"outer": 0.0, "h": 0.0, "v": 0.0}},
}
STYLE_NAMES = {"simple": "Sencilla", "header": "Encabezado gris", "bands": "Filas alternas",
               "hlines": "Solo líneas horizontales", "none": "Sin bordes"}


def new_table(rows=3, cols=3, style="header", color="#000000") -> dict:
    rows, cols = max(1, int(rows)), max(1, int(cols))
    t = {"rows": rows, "cols": cols, "cw": [1 / cols] * cols, "rh": [1 / rows] * rows, "cells": {},
         "fill": None, "header": False, "header_fill": "#d9d9d9", "bands": False, "band_fill": "#f2f2f2",
         "borders": {g: {"color": color, "width": 0.75} for g in ("outer", "h", "v")},
         "font": "Arial", "size": 10, "color": None}
    apply_style(t, style)
    return t


def apply_style(t: dict, key: str):
    """Estilo de tabla listo: encabezado, filas alternas y qué bordes se ven. Los colores propios de celdas se respetan."""
    st = STYLES.get(key, STYLES["simple"])
    t["header"], t["bands"] = st["header"], st["bands"]
    for g, w in st["lines"].items():
        t["borders"][g]["width"] = w
    t["hl_outer"] = bool(st.get("outer_hv"))               # «solo horizontales»: línea arriba y abajo, sin laterales


# ── celdas ────────────────────────────────────────────────────────────────
def key(r, c) -> str: return f"{r},{c}"


def cell(t, r, c) -> dict:
    return t["cells"].get(key(r, c), {})


def set_cell(t, r, c, **kw):
    d = t["cells"].setdefault(key(r, c), {})
    d.update(kw)
    if not d: t["cells"].pop(key(r, c), None)


def reset_cell(t, r, c):
    """«Restablecer formato»: la celda vuelve al estilo de la tabla (conserva su texto)."""
    txt = cell(t, r, c).get("text", "")
    t["cells"].pop(key(r, c), None)
    if txt: set_cell(t, r, c, text=txt)


def cells_in(t, r0, c0, r1, c1):
    for r in range(min(r0, r1), max(r0, r1) + 1):
        for c in range(min(c0, c1), max(c0, c1) + 1):
            if 0 <= r < t["rows"] and 0 <= c < t["cols"]: yield r, c


def fill_of(t, r, c):
    """Relleno efectivo de una celda (hex o None), según la prioridad documentada arriba."""
    d = cell(t, r, c)
    if "fill" in d: return d["fill"]
    if t.get("header") and r == 0: return t.get("header_fill")
    first = 1 if t.get("header") else 0
    if t.get("bands") and r >= first and (r - first) % 2 == 1: return t.get("band_fill")
    return t.get("fill")


def is_dark(hx) -> bool:
    if not hx: return False
    c = QColor(hx)
    return (c.red() * 299 + c.green() * 587 + c.blue() * 114) / 1000 < 128


def text_color_of(t, r, c) -> str:
    """Color de la letra: el de la celda, el de la tabla o automático (blanco sobre un relleno oscuro)."""
    d = cell(t, r, c)
    if d.get("color"): return d["color"]
    if t.get("color"): return t["color"]
    return "#ffffff" if is_dark(fill_of(t, r, c)) else "#000000"


def font_of(t, r, c) -> dict:
    d = cell(t, r, c)
    return {"font": t.get("font", "Arial"), "size": d.get("size", t.get("size", 10)),
            "bold": d.get("bold", bool(t.get("header") and r == 0)), "italic": d.get("italic", False),
            "align": d.get("align", "left")}


# ── geometría ─────────────────────────────────────────────────────────────
def edges(fracs, start, length) -> list:
    out, acc = [start], start
    for f in fracs:
        acc += f * length; out.append(acc)
    out[-1] = start + length
    return out


def cell_at(t, x0, y0, w, h, x, y):
    """(fila, columna) bajo el punto, o None si cae fuera."""
    if not (x0 <= x <= x0 + w and y0 <= y <= y0 + h): return None
    xs, ys = edges(t["cw"], x0, w), edges(t["rh"], y0, h)
    c = next((i for i in range(t["cols"]) if x <= xs[i + 1]), t["cols"] - 1)
    r = next((i for i in range(t["rows"]) if y <= ys[i + 1]), t["rows"] - 1)
    return r, c


def resize_line(t, axis, i, frac_delta, minimum=0.03):
    """Mover la línea interior `i` (entre la columna/fila i-1 e i): pasa espacio de una a otra."""
    fr = t["cw"] if axis == "v" else t["rh"]
    a, b = fr[i - 1], fr[i]
    d = max(minimum - a, min(b - minimum, frac_delta))
    fr[i - 1], fr[i] = a + d, b - d


# ── estructura ────────────────────────────────────────────────────────────
def _remap(t, fn):
    new = {}
    for k, v in t["cells"].items():
        r, c = map(int, k.split(","))
        rc = fn(r, c)
        if rc is not None: new[key(*rc)] = v
    t["cells"] = new


def insert_row(t, at):
    at = max(0, min(at, t["rows"]))
    _remap(t, lambda r, c: (r + 1 if r >= at else r, c))
    h = 1 / (t["rows"] + 1)
    t["rh"] = [f * (1 - h) for f in t["rh"]]; t["rh"].insert(at, h); t["rows"] += 1


def delete_row(t, at):
    if t["rows"] <= 1: return
    _remap(t, lambda r, c: None if r == at else (r - 1 if r > at else r, c))
    gone = t["rh"].pop(at); t["rh"] = [f / (1 - gone) for f in t["rh"]]; t["rows"] -= 1


def insert_col(t, at):
    at = max(0, min(at, t["cols"]))
    _remap(t, lambda r, c: (r, c + 1 if c >= at else c))
    w = 1 / (t["cols"] + 1)
    t["cw"] = [f * (1 - w) for f in t["cw"]]; t["cw"].insert(at, w); t["cols"] += 1


def delete_col(t, at):
    if t["cols"] <= 1: return
    _remap(t, lambda r, c: None if c == at else (r, c - 1 if c > at else c))
    gone = t["cw"].pop(at); t["cw"] = [f / (1 - gone) for f in t["cw"]]; t["cols"] -= 1


# ── bordes ────────────────────────────────────────────────────────────────
def set_borders(t, group, color=None, width=None):
    """Bordes por grupos: all, outer, inner, h, v o none. Los grupos que no se nombran quedan como estaban,
    salvo en h/v («solo horizontales/verticales»), que ocultan el otro sentido interior."""
    b = t["borders"]
    targets = {"all": ("outer", "h", "v"), "outer": ("outer",), "inner": ("h", "v"), "h": ("h",), "v": ("v",),
               "none": ("outer", "h", "v")}[group]
    for g in targets:
        if color: b[g]["color"] = color
        b[g]["width"] = 0.0 if group == "none" else (width if width is not None else (b[g]["width"] or 0.75))
    if group == "h": b["v"]["width"] = 0.0
    if group == "v": b["h"]["width"] = 0.0
    t["hl_outer"] = False


def visible_borders(t) -> list:
    return [g for g in ("outer", "h", "v") if t["borders"][g]["width"] > 0]


def restyle_borders(t, color=None, width=None):
    """Lápiz de la barra de formato con la tabla: cambia los bordes que se ven (o todos si no se ve ninguno)."""
    groups = visible_borders(t) or ["outer", "h", "v"]
    for g in groups:
        if color: t["borders"][g]["color"] = color
        if width is not None: t["borders"][g]["width"] = max(0.0, width)


def clone(t) -> dict: return copy.deepcopy(t)
