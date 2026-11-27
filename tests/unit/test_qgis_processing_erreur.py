"""Un algorithme Processing en échec rapporte le message de l'outil (rapport Ubuntu, 2026-11-27).

« Le journal n'est pas assez précis pour savoir ce qui échoue dans la commande pdal » : processing.run ne
lève que « There were errors executing the algorithm », le message de PDAL reste dans le feedback.
"""
import sys
import types

import pytest

from pipeline.ign.products.qgis_processing import run_qgis_algorithm


class _Feedback:
    def __init__(self, avant=""):
        self._log = avant

    def textLog(self):
        return self._log


def _faux_processing(monkeypatch, fb_texte):
    mod = types.ModuleType("processing")

    def run(algo, params, feedback=None, context=None):
        feedback._log += fb_texte
        raise RuntimeError("There were errors executing the algorithm.")

    mod.run = run
    monkeypatch.setitem(sys.modules, "processing", mod)


def test_le_message_de_l_outil_remonte(monkeypatch):
    _faux_processing(monkeypatch, "pdal_wrench to_raster_tin\nERROR: readers.las: Unable to open stream\n")
    fb = _Feedback(avant="ancienne dalle : tout va bien\n")
    with pytest.raises(RuntimeError) as exc:
        run_qgis_algorithm("pdal:exportrastertin", {}, feedback=fb)
    msg = str(exc.value)
    assert "Unable to open stream" in msg and "There were errors" in msg
    assert "ancienne dalle" not in msg   # seulement ce que CET appel a écrit


def test_sans_feedback_l_erreur_d_origine(monkeypatch):
    _faux_processing(monkeypatch, "")
    mod = sys.modules["processing"]
    mod.run = lambda *a, **k: (_ for _ in ()).throw(ValueError("x"))
    with pytest.raises(ValueError):
        run_qgis_algorithm("pdal:density", {})
