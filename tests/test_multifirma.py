# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Fernando Erazo
"""Multifirma (varios PDF de una carpeta con una sola contraseña) y campo de zoom editable."""
import os
import pymupdf
import pytest

pytest.importorskip("pyhanko")
from core import signing  # noqa: E402
from tests.test_firma import _cert  # noqa: E402


def _carpeta(tmp_path):
    d = tmp_path / "docs"; (d / "sub").mkdir(parents=True)
    for name in ("a.pdf", "b.pdf", "sub/c.pdf"):
        doc = pymupdf.open(); doc.new_page().insert_text((72, 72), name); doc.new_page(); doc.save(str(d / name))
    doc = pymupdf.open(); doc.new_page()                                    # uno con contraseña de apertura
    doc.save(str(d / "clave.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    return str(d)


def test_sign_batch_firma_todos_y_registra(tmp_path):
    folder, p12 = _carpeta(tmp_path), _cert(tmp_path)
    out = str(tmp_path / "firmados")
    from core import batch
    files = batch.find_pdfs(folder, True)
    signer = signing.load_signer(p12, "clave123")                         # la clave se abre una sola vez
    res = signing.sign_batch(files, folder, out, signer, {"page": "first", "style": "text"})
    ok = [r for r in res if not r[2]]; bad = [r for r in res if r[2]]
    assert len(ok) == 3 and len(bad) == 1 and bad[0][0].endswith("clave.pdf")
    assert os.path.isfile(os.path.join(out, "sub", "c_firmado.pdf"))      # misma estructura de subcarpetas
    for src, dst, _, name in ok:
        assert name == "FERNANDO ERAZO PRUEBA"
        sigs = signing.list_signatures(dst)
        assert len(sigs) == 1 and sigs[0]["integra"]
        assert "Firmado digitalmente" in pymupdf.open(dst)[0].get_text()   # en la primera página
        assert pymupdf.open(src).is_pdf and not signing.has_signatures(pymupdf.open(src))   # original intacto
    csv = open(os.path.join(out, "registro_firmas.csv"), encoding="utf-8-sig").read()
    assert csv.count("\n") == 5 and "FERNANDO ERAZO PRUEBA" in csv and "clave123" not in csv


def test_sign_batch_cancelar(tmp_path):
    folder, p12 = _carpeta(tmp_path), _cert(tmp_path)
    from core import batch
    res = signing.sign_batch(batch.find_pdfs(folder, False), folder, str(tmp_path / "o"),
                             signing.load_signer(p12, "clave123"), {}, cancelled=lambda: True)
    assert res == []


def test_multifirma_desde_la_app(qapp, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QDialog, QMessageBox
    from ui.main_window import MainWindow
    from ui import signature_ui, batch_ui
    folder, p12 = _carpeta(tmp_path), _cert(tmp_path)
    w = MainWindow()
    seen = {}

    def exec_(self):
        assert self.cb_pos.findData("pick") < 0                          # en lote no se elige con el ratón
        self.ed_in.setText(folder); self.cb_sub.setChecked(False)
        self.ed_cert.setText(p12); self.ed_pw.setText("clave123")
        self.cb_src.setCurrentIndex(self.cb_src.findData("file")); self.cb_tsa.setChecked(False)
        self.accept(); seen["dlg"] = self
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(signature_ui.BatchSignDialog, "exec", exec_)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: pytest.fail(a[2]))
    report = {}
    monkeypatch.setattr(batch_ui, "show_report", lambda win, res, out, total, title=None: report.update(res=res, out=out, total=total))
    signature_ui.batch_sign(w)
    assert report["total"] == 3 and sum(1 for r in report["res"] if not r[2]) == 2   # a, b firmados; clave.pdf falla
    assert report["out"] == os.path.join(folder, "Firmados")
    assert seen["dlg"].ed_pw.text() == ""                                # la contraseña se olvida al terminar
    # un segundo lote no vuelve a firmar los «_firmado.pdf» ni lo que hay en la carpeta de salida
    assert all(not f.endswith("_firmado.pdf") for f in signature_ui.batch_files(folder, report["out"], True))


def test_zoom_escrito(qapp, tmp_path):
    from ui.main_window import MainWindow
    p = str(tmp_path / "z.pdf"); d = pymupdf.open(); d.new_page(); d.save(p)
    w = MainWindow(); w._open_path(p)
    w.zoom_lbl.setText("150%"); w._zoom_typed()
    assert w.zoom_lbl.text() == "150%" and abs(w._viewer.zoom - 2.25) < 0.01
    w.zoom_lbl.setText("9999"); w._zoom_typed()
    assert w.zoom_lbl.text() == "400%"
    w.zoom_lbl.setText("abc"); w._zoom_typed()
    assert w.zoom_lbl.text() == "400%"                                   # texto no válido: se restaura
