# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Insertar tabla: filas, columnas y estilo de partida."""
from PyQt6.QtWidgets import QDialog, QFormLayout, QSpinBox, QComboBox, QDialogButtonBox, QLabel

from core import table as tb
from core.i18n import T
from ui.styles import DIALOG_SS


class TableDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Insertar tabla")); self.setStyleSheet(DIALOG_SS)
        f = QFormLayout(self)
        self.sp_r = QSpinBox(); self.sp_r.setRange(1, 60); self.sp_r.setValue(3)
        self.sp_c = QSpinBox(); self.sp_c.setRange(1, 20); self.sp_c.setValue(3)
        self.cb = QComboBox()
        for k, label in tb.STYLE_NAMES.items(): self.cb.addItem(T(label), k)
        self.cb.setCurrentIndex(max(0, self.cb.findData("header")))
        f.addRow(T("Filas:"), self.sp_r); f.addRow(T("Columnas:"), self.sp_c); f.addRow(T("Estilo:"), self.cb)
        note = QLabel(T("Doble clic en una celda para escribir; Tab pasa a la siguiente. Clic derecho: filas, "
                        "columnas, bordes, estilo y formato del texto."))
        note.setWordWrap(True); note.setObjectName("muted"); f.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(T("Insertar"))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Cancelar"))
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    @property
    def rows(self): return self.sp_r.value()

    @property
    def cols(self): return self.sp_c.value()

    @property
    def style(self): return self.cb.currentData()
