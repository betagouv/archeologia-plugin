# -*- coding: utf-8 -*-
"""Recette §§ 109 et 110 hors écran : grands fichiers et nuages LiDAR mis en dalles de 1 km.

    python-qgis.bat dev/controle_mise_en_dalles.py interface --mnt <dossier> --nuages <dossier> --sortie <dossier>
    python-qgis.bat dev/controle_mise_en_dalles.py traitement --mode local_laz --source <dossier> --resultats <dossier>
                    --sortie <dossier> [--produits MNT,DENSITE] [--annuler-sur "Mise en dalles"]

``interface`` : ce que l'étape 1 et l'étape 4 disent de chaque jeu. ``--mnt`` contient ``ref_dalles``, ``grand``,
``dalles_500m``, ``fin_10cm`` et ``ld_grand`` ; ``--nuages`` contient ``grand_2x2``, ``morceaux_500m``,
``dalles_origine`` et ``sans_crs`` ; les mosaïques virtuelles et les nuages qui se recouvrent sont fabriqués ici.

``traitement`` : un vrai traitement lancé par le bouton de l'assistant ; écrit ce que la frise et le journal ont
montré (``observations.json``) et une capture par étape. ``--annuler-sur`` clique « Annuler » dès que le journal
porte ce texte.

À lancer sous les deux QGIS. Verdicts dans ``<sortie>/verdicts.json`` et ``controles.txt``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rendu_hors_ecran import _app, _processing_hors_ecran  # noqa: E402

VERDICTS: dict = {}
LOG = None


def log(*parts):
    LOG.write(" ".join(str(p) for p in parts) + "\n")
    LOG.flush()


def verdict(nom: str, ok: bool, preuve) -> None:
    VERDICTS[nom] = {"ok": bool(ok), "preuve": str(preuve)}
    log(f"[{'OK' if ok else 'KO'}] {nom} : {preuve}")


def pump(app, n=8):
    for _ in range(n):
        app.processEvents()


def _attendre(app, condition, limite=120.0) -> bool:
    fin = time.monotonic() + limite
    while not condition() and time.monotonic() < fin:
        app.processEvents()
        time.sleep(0.02)
    pump(app)
    return condition()


class Assistant:
    """L'assistant sur une source : textes de l'étape 1 et lignes de l'étape 4."""

    def __init__(self, app, sortie: Path, resultats: Path):
        from archeo.src.ui.wizard_dialog import WizardDialog

        self.app, self.sortie = app, sortie
        self.w = WizardDialog()
        self.w.show()
        self.w.resize(1120, 700)
        pump(app)
        self.w._source_page._output_edit.setText(str(resultats))
        self.gabarits = set()

    def etape1(self, nom: str, mode: str, source: Path) -> str:
        w, sp = self.w, self.w._source_page
        w._goto_step(1)
        sp._on_mode_clicked(mode)
        sp._poser_la_source(str(source))
        _attendre(self.app, lambda: not sp.lecture_en_cours(), 300)
        self.gabarits.add((sp._frise_card.height(), sp._zone_card.height(), sp._resultats_card.height(), w.width()))
        w.grab().save(str(self.sortie / f"etape1_{nom}.png"))
        lignes = [(str(t.property("kind")), getattr(t, "_texte", "")) for _p, t in sp._attendu._lignes]
        return json.dumps({"resume": sp._apercu.textes(), "liste": lignes}, ensure_ascii=False, default=str)

    def etape4(self, nom: str):
        """``(statut, [textes des lignes], bouton actif)``."""
        from qgis.PyQt.QtWidgets import QLabel

        w = self.w
        w._goto_step(4)
        _attendre(self.app, lambda: w._launch_page._preflight_status != "pending", 150)
        w.grab().save(str(self.sortie / f"etape4_{nom}.png"))
        textes = [x.text() for x in w._launch_page._preflight_host.findChildren(QLabel)]
        return w._launch_page._preflight_status, textes, w._next_btn.isEnabled()


def _ligne(textes, nom):
    """``(symbole, détail)`` de la ligne d'étape 4 nommée ``nom``, ou ``None``."""
    if nom not in textes:
        return None
    k = textes.index(nom)
    return textes[k - 1], textes[k + 1]


def _nuages_qui_se_recouvrent(dossier: Path) -> None:
    from archeo.src.pipeline.executables import trouver_executable

    for nom, x0 in (("bande_ouest.laz", 923000), ("bande_est.laz", 923300)):
        p = {"pipeline": [{"type": "readers.faux", "mode": "uniform", "count": 2000,
                           "bounds": f"([{x0},{x0 + 699}],[6684000,6684999],[100,110])"},
                          {"type": "writers.las", "filename": str(dossier / nom), "compression": "laszip",
                           "a_srs": "EPSG:2154", "scale_x": 0.01, "scale_y": 0.01, "scale_z": 0.01,
                           "offset_x": "auto", "offset_y": "auto", "offset_z": "auto"}]}
        f = dossier / "p.json"
        f.write_text(json.dumps(p), encoding="utf-8")
        subprocess.run([trouver_executable("pdal"), "pipeline", str(f)], capture_output=True, check=True)
        f.unlink()


def interface(app, a) -> None:
    from osgeo import gdal

    travail = Path(tempfile.mkdtemp(prefix="archeo_dalles_"))
    seul, avec, bandes = travail / "vrt_seul", travail / "vrt_avec_ses_dalles", travail / "recouvrement"
    for d in (seul, avec, bandes):
        d.mkdir()
    dalles = sorted((a.mnt / "ref_dalles").glob("*.tif"))
    gdal.BuildVRT(str(seul / "departement.vrt"), [str(t) for t in dalles]).FlushCache()
    copies = [shutil.copy2(t, avec / t.name) for t in dalles]
    gdal.BuildVRT(str(avec / "mosaique.vrt"), [str(t) for t in copies]).FlushCache()
    _nuages_qui_se_recouvrent(bandes)
    x = Assistant(app, a.sortie, travail / "resultats")

    # -- § 109 : rasters
    t = x.etape1("mnt_dalles", "existing_mnt", a.mnt / "ref_dalles")
    verdict("109.1 des dalles de 1 km ne portent pas la mention", "en dalles de" not in t, t)
    s4, l4, _ = x.etape4("mnt_dalles")
    verdict("109.2 des dalles de 1 km : pas de ligne « Traitement en dalles »", "Traitement en dalles" not in l4, s4)
    for num, nom, dossier, mention, detail in (
            ("109.1/2 grand MNT", "mnt_grand", a.mnt / "grand", "traité en dalles de 1 km", r"1 fichier de 2 × 2 km traité en 4 dalles de 1 km"),
            ("109.6 dalles de 500 m", "mnt_500m", a.mnt / "dalles_500m", "traités en dalles de 1 km", r"16 fichiers jointifs traités comme un seul relief.*4 dalles"),
            ("109.8 .vrt seul", "mnt_vrt_seul", seul, "traité en dalles de 1 km", r"1 fichier de 2 × 2 km traité en 4 dalles de 1 km"),
            ("109.9 MNT à 0,10 m", "mnt_fin", a.mnt / "fin_10cm", "traité en dalles de 250 m", r"dalles de 250 m")):
        t = x.etape1(nom, "existing_mnt", dossier)
        verdict(f"{num} · étape 1", mention in t, t)
        s4, l4, actif = x.etape4(nom)
        li = _ligne(l4, "Traitement en dalles")
        verdict(f"{num} · étape 4", li is not None and li[0] == "✓" and re.search(detail, li[1], re.S) and actif, f"{s4} ; {li}")
    t = x.etape1("mnt_vrt_avec", "existing_mnt", avec)
    verdict("109.8 .vrt posé avec ses dalles : ignoré, 4 fichiers", "4 fichiers" in t and "en dalles de" not in t, t)
    t = x.etape1("indice_grand", "existing_rvt", a.mnt / "ld_grand")
    verdict("109.7 grand indice · étape 1", "analysé par dalle de 1 km" in t, t)

    # -- § 110 : nuages
    for num, nom, dossier, attendus, ligne in (
            ("110.1 grand nuage", "nuage_grand", a.nuages / "grand_2x2",
             ("1 nuage sera découpé en dalles de 1 km", "au plus 4 dalles"), "sera découpé"),
            ("110.2 morceaux", "nuage_morceaux", a.nuages / "morceaux_500m",
             ("16 nuages seront réunis en dalles de 1 km", "au plus 4 dalles"), "seront réunis"),
            ("110.8 sans système de coordonnées", "nuage_sans_crs", a.nuages / "sans_crs", ("supposé",), "")):
        t = x.etape1(nom, "local_laz", dossier)
        verdict(f"{num} · étape 1", all(m in t for m in attendus) and '["ko"' not in t, t)
        s4, l4, actif = x.etape4(nom)
        li = _ligne(l4, "Mise en dalles de 1 km des nuages")
        verdict(f"{num} · étape 4", li is not None and li[0] == "✓" and ligne in li[1] and actif, f"{s4} ; {li}")
        if nom == "nuage_grand":
            bulles = [b.toolTip() for _p, b in x.w._source_page._attendu._lignes]
            verdict("110.1 l'infobulle de l'étape 1 est la phrase de l'étape 4",
                    li is not None and any(b and li[1].startswith(b.strip()) for b in bulles), bulles)
        if "sans_crs" in nom:
            verdict("110.8 · étape 4 dit EPSG:2154 supposé", any("2154" in v and "suppos" in v for v in l4),
                    [v for v in l4 if "2154" in v])
    x.etape1("nuage_dalles", "local_laz", a.nuages / "dalles_origine")
    s4, l4, _ = x.etape4("nuage_dalles")
    verdict("110.7 dossier déjà en dalles : aucune ligne de mise en dalles", not [v for v in l4 if "ise en dalles" in v], s4)
    x.etape1("nuage_recouvrement", "local_laz", bandes)
    s4, l4, actif = x.etape4("nuage_recouvrement")
    li = _ligne(l4, "Recouvrement des nuages")
    verdict("110.3 deux nuages qui se recouvrent : ⚠, bouton actif", li is not None and li[0] == "⚠" and actif, f"{s4} ; {li}")
    # Disque presque plein : la place libre est lue par shutil.disk_usage, on la dit de 50 Mo.
    vrai = shutil.disk_usage
    shutil.disk_usage = lambda p: type(vrai(p))(10 ** 12, 10 ** 12 - 50 * 2 ** 20, 50 * 2 ** 20)
    try:
        x.etape1("nuage_disque_plein", "local_laz", a.nuages / "grand_2x2")
        x.w._launch_page._preflight_status = "pending"
        s4, l4, actif = x.etape4("nuage_disque_plein")
    finally:
        shutil.disk_usage = vrai
    li = _ligne(l4, "Place sur le disque pour la mise en dalles")
    verdict("110.3 disque presque plein : ⚠, bouton actif", li is not None and li[0] == "⚠" and actif, f"{s4} ; {li}")
    verdict("109.1/110.1 hauteurs des blocs et largeur de la fenêtre inchangées dans tous les cas",
            len(x.gabarits) == 1, sorted(x.gabarits))
    shutil.rmtree(travail, ignore_errors=True)


def traitement(app, a) -> None:
    x = Assistant(app, a.sortie, a.resultats)
    w = x.w
    cfg = json.loads(json.dumps(w._config))
    voulus = set(a.produits.split(","))
    cfg["app"]["files"].update({"data_mode": a.mode, "output_dir": str(a.resultats), "input_file": "",
                                "local_laz_dir": str(a.source) if a.mode == "local_laz" else "",
                                "existing_mnt_dir": str(a.source) if a.mode == "existing_mnt" else "",
                                "existing_rvt_dir": str(a.source) if a.mode == "existing_rvt" else ""})
    cfg["processing"]["products"] = {k: k in voulus for k in cfg["processing"]["products"]}
    cfg["processing"]["max_workers"] = 2
    cfg["computer_vision"]["enabled"] = False
    w._apply_config(cfg)
    pump(app)
    x.etape1("lancement", a.mode, a.source)
    s4, _l4, actif = x.etape4("lancement")
    verdict("lancement possible", actif, s4)
    v, vues, annule = w._run_view, [], False
    w._next_btn.click()
    debut = time.monotonic()
    while time.monotonic() - debut < a.limite:
        app.processEvents()
        time.sleep(0.02)
        actives = [(s._caption.text(), s._subtitle.text()) for s in v._timeline._steps
                   if s._circle.property("state") == "active"]
        if actives and (not vues or vues[-1] != actives[0]):
            vues.append(actives[0])
            pump(app)       # le titre passé en gras n'est remis en page qu'au tour suivant
            w.grab().save(str(a.sortie / f"vue_{len(vues):02d}.png"))
        if a.annuler_sur and not annule and a.annuler_sur in v._journal.toPlainText():
            annule = True
            v._cancel_btn.click()
        if not v._running and vues:
            break
    pump(app, 20)
    w.grab().save(str(a.sortie / "fin.png"))
    journal = v._journal.toPlainText()
    fin = v._fil_gauche.text()
    (a.sortie / "observations.json").write_text(json.dumps(
        {"frise": vues, "fin": fin, "journal": journal.splitlines()}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.annuler_sur:
        verdict("la frise dit « Annulé », pas « échec »", annule and fin.startswith("Annulé"), fin)
        verdict("le journal ne dit pas d'échec", "✗" not in journal and "❌" not in journal and "nnul" in journal,
                [li for li in journal.splitlines() if "nnul" in li])
    else:
        verdict("la frise dit « Terminé »", fin.startswith("✓ Terminé"), fin)
        verdict("la frise compte des dalles", any("dalle" in s for _c, s in vues), vues)


def main() -> int:
    global LOG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("partie", choices=("interface", "traitement"))
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--mnt", type=Path)
    p.add_argument("--nuages", type=Path)
    p.add_argument("--mode", default="local_laz")
    p.add_argument("--source", type=Path)
    p.add_argument("--resultats", type=Path)
    p.add_argument("--produits", default="MNT,DENSITE")
    p.add_argument("--annuler-sur", default="")
    p.add_argument("--limite", type=float, default=1500, help="secondes au bout desquelles le contrôle renonce")
    a = p.parse_args()
    a.sortie.mkdir(parents=True, exist_ok=True)
    LOG = open(a.sortie / "controles.txt", "w", encoding="utf-8")
    app = _app(1.0)
    _processing_hors_ecran(log)
    try:
        (interface if a.partie == "interface" else traitement)(app, a)
    except Exception:  # noqa: BLE001
        verdict("exception", False, traceback.format_exc())
    (a.sortie / "verdicts.json").write_text(json.dumps(VERDICTS, ensure_ascii=False, indent=1), encoding="utf-8")
    ko = [n for n, v in VERDICTS.items() if not v["ok"]]
    log(f"{len(VERDICTS) - len(ko)} contrôles sur {len(VERDICTS)} réussis")
    log("RESULTAT :", "ECHEC" if ko else "OK")
    LOG.close()
    return 1 if ko else 0


if __name__ == "__main__":
    os._exit(main())   # exitQgis fait une faute de segmentation bénigne hors écran
