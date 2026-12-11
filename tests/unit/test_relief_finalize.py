"""La mesure du relief dans la finalisation (2026-12-12) : quand elle se fait, ce qu'elle dit, et où elle
s'affiche (formulaire, infobulle). Jamais bloquante ; jamais un filtre ni une entrée de la fiabilité."""
from pathlib import Path

from src.app.services import finalize_service as fs
from src.app.services import fiabilite as fb
from src.app.services import relief_detections as rd

SRC = Path(__file__).resolve().parents[2] / "src"


class _Narrateur:
    def __init__(self):
        self.dits = []

    def relief(self, phrase):
        self.dits.append(phrase)


class _Reporter:
    def __init__(self):
        self.infos = []

    def info(self, m):
        self.infos.append(m)


def _appel(tmp_path, monkeypatch, outcome="success", rasters=("mnt", "densite"), ecrire=None):
    det = tmp_path / "livrable" / "detections"
    det.mkdir(parents=True, exist_ok=True)
    vus = {}
    monkeypatch.setattr(rd, "rasters_du_traitement", lambda d: rasters)

    def faux(det_dir, mnt, densite=None, annule=None):
        vus.update(det=det_dir, mnt=mnt, densite=densite)
        return rd.Bilan(mesurees=184, non_mesurables=14, couches=3, qualite=densite is not None)

    monkeypatch.setattr(rd, "ecrire", ecrire or faux)
    n, r = _Narrateur(), _Reporter()
    return fs._relief_detections(tmp_path, det, outcome, r, n, None), n, r, vus


def test_mesure_faite_et_dite(tmp_path, monkeypatch):
    bilan, n, _r, vus = _appel(tmp_path, monkeypatch)
    assert vus["mnt"] == "mnt" and vus["densite"] == "densite"
    assert n.dits == ["Relief mesuré : 184 détections, 14 sans mesure (bord de zone, sans donnée ou emprise trop petite)"]
    assert bilan.en_dict() == {"methode": "anneau-plan-1", "mesurees": 184, "non_mesurables": 14, "qualite": True}


def test_traitement_en_echec_annule_ou_sans_detection_rien(tmp_path, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("ne doit pas être appelé")
    for outcome in ("failed", "cancelled"):
        bilan, n, _r, _v = _appel(tmp_path, monkeypatch, outcome=outcome, ecrire=interdit)
        assert bilan is None and n.dits == []
    monkeypatch.setattr(rd, "ecrire", interdit)
    assert fs._relief_detections(tmp_path, tmp_path / "absent", "success", _Reporter(), _Narrateur(), None) is None


def test_sans_mnt_rien_d_ecrit_et_c_est_dit_au_journal_technique(tmp_path, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("ne doit pas être appelé")
    bilan, n, r, _v = _appel(tmp_path, monkeypatch, rasters=(None, None), ecrire=interdit)
    assert bilan is None and n.dits == [] and any("modèle numérique de terrain" in m for m in r.infos)


def test_une_erreur_ne_bloque_jamais(tmp_path, monkeypatch):
    def casse(*a, **k):
        raise OSError("fichier verrouillé")
    bilan, n, r, _v = _appel(tmp_path, monkeypatch, ecrire=casse)
    assert bilan is None and n.dits == [] and any("relief non mesuré" in m.lower() for m in r.infos)


def test_la_mesure_precede_les_axes_et_centres():
    """Les axes et centres recopient les attributs de leur polygone : mesurer avant, pour qu'ils en héritent."""
    code = (SRC / "app" / "services" / "finalize_service.py").read_text(encoding="utf-8")
    corps = code[code.index("def finalize_pipeline"):]
    assert corps.index("_relief_detections(") < corps.index("_ecrire_axes_centres(")
    assert 'meta["relief"]' in corps


def test_formulaire_alias_et_lecture_seule():
    code = (SRC / "ui" / "qgs_writer.py").read_text(encoding="utf-8")
    ns = {}
    debut, fin = code.index("_ALIASES = {"), code.index("def _add_rasters")
    exec(code[debut:fin], ns)                                    # deux littéraux, sans import
    for champ in rd.CHAMPS:
        assert champ in ns["_ALIASES"] and champ in ns["_READONLY"], champ
        assert f'"{champ}"' in code[code.index("def _apply_validation_form"):]   # posé dans l'onglet
    assert ns["_ALIASES"]["relief_m"] == "relief (m)" and ns["_ALIASES"]["sol_mesure_pct"] == "sol mesuré (%)"
    assert "fiabilite" not in rd.CHAMPS


def test_infobulle_dit_le_relief_quand_il_est_mesure():
    html = fb.maptip_html([], "m", structure="Tumulus")
    assert "'relief_m'" in html and "'forme'" in html and "'diametre_m'" in html and "'largeur_m'" in html
    assert "'sol_mesure_pct'" in html and "relief en partie interpolé" in html
    assert html.index("'relief_m'") < html.index("Score brut")
