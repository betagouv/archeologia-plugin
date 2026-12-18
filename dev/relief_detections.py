"""Mesure le relief des détections d'un traitement **déjà fait** (relief, forme, dimension, sol mesuré).

Le plugin fait cette mesure à la fin de chaque traitement. Cet outil la rejoue sur un dossier de sortie
existant, sans relancer la détection : mêmes fonctions (``app/services/relief_detections``), puis les
axes et centres sont récrits pour porter les mêmes valeurs.

    C:/OSGeo4W/bin/python-qgis.bat dev/relief_detections.py <dossier de sortie> [--projet]

- écrit les champs dans ``livrable/detections/**.gpkg`` et ``relief`` dans ``livrable/traitement.json`` ;
- écrit ``<dossier>/relief_detections.txt`` : le bilan, puis par couche le nombre de détections par forme
  et le relief médian (le ``.bat`` avale la sortie : lire ce fichier) ;
- ``--projet`` : récrit aussi ``livrable/projet.qgs`` avec le code courant (alias, relief, courbes).

**Il écrit dans le dossier** : à lancer sur un dossier que l'on veut mettre à jour, ou sur une copie.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sqlite3
import statistics
import sys
import time
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RACINE = Path(__file__).resolve().parents[1]
_pkg = types.ModuleType("archeo")
_pkg.__path__ = [str(RACINE)]
sys.modules["archeo"] = _pkg


def resume_des_couches(det_dir: Path):
    """``(couche, effectif, formes, relief médian en valeur absolue, sol mesuré médian)`` par couche mesurée."""
    from archeo.src.app.services.contexte_gpkg import couches_de_detections

    for gpkg, couche in couches_de_detections(det_dir):
        with sqlite3.connect(f"file:{gpkg.as_posix()}?mode=ro", uri=True) as con:
            colonnes = {r[1] for r in con.execute(f'PRAGMA table_info("{couche}")')}
            if "relief_m" not in colonnes:
                continue
            qualite = ', "sol_mesure_pct"' if "sol_mesure_pct" in colonnes else ", NULL"
            lignes = list(con.execute(f'SELECT "relief_m", "forme"{qualite} FROM "{couche}"'))
        reliefs = [abs(r) for r, _f, _q in lignes if r is not None]
        sols = [q for _r, _f, q in lignes if q is not None]
        formes = collections.Counter(f or "sans forme" if r is not None else "non mesurable" for r, f, _q in lignes)
        yield (couche, len(lignes), dict(formes), statistics.median(reliefs) if reliefs else None,
               statistics.median(sols) if sols else None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sortie", type=Path, help="dossier de sortie d'un traitement (contient livrable/)")
    ap.add_argument("--projet", action="store_true", help="récrit aussi livrable/projet.qgs")
    a = ap.parse_args(argv)
    lignes = []

    def journal(m):
        lignes.append(str(m))
        (a.sortie / "relief_detections.txt").write_text("\n".join(lignes), encoding="utf-8")

    from archeo.src.app.services import axes_centres
    from archeo.src.app.services import relief_detections as rd

    det_dir = a.sortie / "livrable" / "detections"
    mnt, densite = rd.rasters_du_traitement(a.sortie)
    journal(f"MNT : {'résolution %.2f m' % mnt.resolution if mnt else 'absent'} · "
            f"Densité : {'résolution %.2f m' % densite.resolution if densite else 'absente'}")
    t0 = time.time()
    bilan = rd.ecrire(det_dir, mnt, densite)
    journal(bilan.phrase or "Aucune détection.")
    journal(f"{bilan.couches} couche(s) en {time.time() - t0:.1f} s")
    if bilan.couches:
        journal(f"axes et centres récrits : {axes_centres.ecrire(det_dir)} couche(s)")
    for couche, n, formes, relief, sol in resume_des_couches(det_dir):
        journal(f"  {couche} : {n} détections · {formes} · relief médian "
                f"{'%.2f m' % relief if relief is not None else '—'}"
                + (f" · sol mesuré médian {sol:.0f} %" if sol is not None else ""))
    trace_p = a.sortie / "livrable" / "traitement.json"
    if trace_p.is_file() and not bilan.motif:
        trace = json.loads(trace_p.read_text(encoding="utf-8"))
        trace["relief"] = bilan.en_dict()
        trace_p.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.projet:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from controle_livrable import reecrire_projet
        from rendu_hors_ecran import _app

        _app(1)
        reecrire_projet(a.sortie)
        journal("projet.qgs récrit")
    journal("RESULTAT : OK")
    os._exit(0)          # la sortie de QGIS hors écran se termine par une faute de segmentation bénigne


if __name__ == "__main__":
    raise SystemExit(main())
