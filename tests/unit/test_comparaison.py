"""Comparer plusieurs coupes : styles, alignement, séries et tableaux, sur des profils posés à la main."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

pytest.importorskip("numpy")
from app.services import comparaison as cmp_  # noqa: E402
from app.services import coupe as cp  # noqa: E402


def _bosse(centre: float, longueur: float = 40.0, hauteur: float = 1.0, base: float = 100.0, emprise: bool = True) -> cp.Profil:
    """Une bosse gaussienne (écart-type 3 m) à ``centre`` mètres de A, sur un sol plat."""
    d = [i * 0.5 for i in range(int(longueur * 2) + 1)]
    return cp.Profil(distances=d, altitudes=[base + hauteur * math.exp(-((x - centre) ** 2) / 18.0) for x in d],
                     dedans=[emprise and abs(x - centre) <= 6 for x in d], sol=[base] * len(d), orientation="ouest → est")


def _coupes(*profils) -> list:
    return [cmp_.Coupe(f"coupe {i}", p, [(0.0, float(i)), (40.0, float(i))], style=i) for i, p in enumerate(profils)]


def test_six_couleurs_distinctes_et_lisibles_sur_clair_et_sombre():
    """Seule la couleur distingue les coupes comparées, toutes en trait plein (décision de l'utilisateur, 2026-12-23)."""
    assert len(cmp_.COULEURS) == cmp_.MAX_COUPES == 6 and len(set(cmp_.COULEURS)) == 6
    for couleur in cmp_.COULEURS:
        rvb = tuple(int(couleur[i:i + 2], 16) for i in (1, 3, 5))
        assert cp.contraste(rvb, (255, 255, 255)) >= 3 and cp.contraste(rvb, (30, 30, 30)) >= 3, couleur


def test_retirer_une_coupe_ne_recolore_pas_les_autres():
    coupes = _coupes(*[_bosse(20)] * 3)
    assert cmp_.style_libre(coupes) == 3
    del coupes[1]
    assert [c.numero for c in coupes] == [1, 3] and cmp_.style_libre(coupes) == 1
    assert cmp_.style_libre(_coupes(*[_bosse(20)] * 6)) is None


def test_alignement_par_defaut():
    assert cmp_.cale_par_defaut([_bosse(20), _bosse(12)]) == "structure"
    assert cmp_.cale_par_defaut([_bosse(20), _bosse(12, emprise=False)]) == "a"


@pytest.mark.parametrize("cale", ["structure", "extreme"])
def test_deux_bosses_decalees_se_rejoignent(cale):
    for centre in (12.0, 25.0):
        s = cmp_.serie(_bosse(centre), cale, True)
        assert max(s, key=lambda q: q[1]) == (pytest.approx(0.0, abs=0.26), pytest.approx(1.0))
    assert cmp_.serie(_bosse(12), "a", False)[24] == (12.0, pytest.approx(101.0))


def test_le_sommet_ou_fond_vaut_pour_un_creux():
    assert cmp_.calage(_bosse(15, hauteur=-0.6), "extreme") == pytest.approx(15.0)


def test_valeur_entre_deux_echantillons_et_hors_du_trait():
    p = cp.Profil(distances=[0.0, 1.0, 2.0], altitudes=[10.0, 11.0, float("nan")], dedans=[False] * 3, sol=[10.0] * 3)
    assert cmp_.valeur_a(p, 0.5, False) == pytest.approx(10.5) and cmp_.valeur_a(p, 1.0, True) == pytest.approx(1.0)
    assert cmp_.valeur_a(p, 1.5, False) is None and cmp_.valeur_a(p, 2.5, False) is None and cmp_.valeur_a(p, -0.5, False) is None


def test_tableau_une_ligne_par_pas_deux_colonnes_par_coupe():
    coupes = _coupes(_bosse(12, 30), _bosse(25, 40, 0.5, 200.0))
    entetes, lignes = cmp_.valeurs(coupes, "structure")
    assert len(entetes) == 5 and entetes[1].startswith("1 · coupe 0") and "altitude" in entetes[4]
    zero = next(ligne for ligne in lignes if ligne[0] == 0)
    assert zero[1:] == [pytest.approx(1.0, abs=0.01), pytest.approx(101.0, abs=0.01), pytest.approx(0.5, abs=0.01), pytest.approx(200.5, abs=0.01)]
    assert lignes[0][0] == pytest.approx(-25.0) and lignes[0][1] is None and lignes[0][3] is not None
    texte = cmp_.csv(coupes, "structure").splitlines()
    assert len(texte) == len(lignes) + 1 and all(ligne.count(";") == 4 for ligne in texte) and "." not in texte[1]


def test_mesures_une_ligne_par_coupe():
    lignes = cmp_.mesures(_coupes(_bosse(20), _bosse(20, emprise=False)))
    assert all(len(ligne) == len(cmp_.COLONNES_MESURES) for ligne in lignes)
    assert lignes[0][:2] == [1, "coupe 0"] and lignes[0][4] == pytest.approx(1.0) and lignes[1][4] is None


def test_des_coupes_empilees_n_ont_pas_d_altitude():
    p = _bosse(20)
    p.altitudes, p.sol, p.empilees = [z - 100 for z in p.altitudes], [0.0] * len(p.distances), [[0.0]]
    assert cmp_.serie(p, "structure", False) == [] and len(cmp_.serie(p, "structure", True)) == len(p.distances)
    assert cmp_.mesures(_coupes(p))[0][-1] is None


def test_les_noms_courts_gardent_leur_place_quand_la_barre_est_pleine():
    """« Trait 1 » devenait « … » entre cinq noms longs (vu en rendu, 2026-12-22)."""
    voulues = [210, 110, 210, 210, 210, 210]
    larges = cmp_.largeurs(voulues, 860, 58)
    assert larges[1] == 110 and sum(larges) <= 860 and max(larges) - min(larges[2:]) <= 2
    assert cmp_.largeurs([90, 110], 860, 58) == [90, 110] and cmp_.largeurs([210] * 6, 200, 58) == [58] * 6


def test_mesures_a_la_meme_precision_d_une_ligne_a_l_autre():
    lignes = cmp_.mesures_en_texte(_coupes(_bosse(20, hauteur=0.4), _bosse(20, emprise=False)))
    assert lignes[0][4] == "0,40" and lignes[0][3] == "40,0" and lignes[1][4] == "" and lignes[0][0] == "1"


def test_le_tableau_porte_la_mesure_demandee_de_chaque_coupe():
    """« Comment fonctionnent les mesures si on a plusieurs coupes ? » (2026-12-23) : la mesure de « Mesurer ▾ » ne
    valait que pour la coupe affichée."""
    coupes = _coupes(_bosse(20), _bosse(20, emprise=False), _bosse(20, hauteur=0.05))
    simple = cmp_.tableau(coupes, "mi")
    assert simple.entetes == list(cmp_.COLONNES_MESURES) and [simple.entetes[j] for j in simple.fortes] == ["Largeur à mi-hauteur (m)"]
    assert simple.bruit == (2,)
    t = cmp_.tableau(coupes, "corde")
    assert t.entetes[2] == "Profondeur entre les bords" and t.fortes == (2,) and all(len(ligne) == len(t.entetes) for ligne in t.lignes)
    assert t.lignes[0][2].endswith("m") and t.lignes[1][2] == "" and t.raisons[(1, 2)] == cmp_.SANS_LIMITES
    assert len(t.a_copier().splitlines()) == 4


def test_ce_qui_est_entre_quand_la_place_manque():
    """« Ajouté : Grand axe et Petit axe » alors qu'une seule coupe tenait."""
    assert cmp_.bilan_des_coupes(["Au quart", "Au milieu", "Aux trois quarts"], 3, "Talus n° 1") == "Ajouté : Au quart, Au milieu et Aux trois quarts de Talus n° 1."
    assert "Ajouté : Grand axe de Tumulus n° 2, sans la suite" in cmp_.bilan_des_coupes(["Grand axe"], 2, "Tumulus n° 2")
    assert cmp_.bilan_de_la_selection(3, 5, True).startswith("3 objets sur 5") and cmp_.bilan_de_la_selection(0, 5, True) == cmp_.PLEINE


def test_les_coupes_sans_altitude_sont_dites():
    coupes = _coupes(_bosse(20), _bosse(20))
    assert cmp_.sans_altitude(coupes) == ""
    coupes[1].profil.empilees = [[0.0]]
    assert "coupe 2, empilée, donc sans altitude" in cmp_.sans_altitude(coupes)


def test_les_fichiers_ont_la_mesure_demandee_qu_aucune_colonne_ne_porte():
    """Le classeur n'avait pas la colonne que le tableau montrait en gras."""
    coupes = _coupes(_bosse(20), _bosse(20, emprise=False))
    assert cmp_.mesure_en_plus(coupes, "mi") == ("", []) == cmp_.mesure_en_plus(coupes, "")
    nom, valeurs = cmp_.mesure_en_plus(coupes, "corde")
    assert nom == "Profondeur entre les bords" and valeurs[0].endswith("m") and valeurs[1] == ""


def test_un_fichier_dit_les_coupes_masquees_et_l_ecart_a_la_pente():
    d = [float(i) for i in range(31)]
    coupes = _coupes(_bosse(20), cp.Profil(distances=d, altitudes=[163.0 - 0.17 * x for x in d], dedans=[False] * 31))
    entetes = cmp_.valeurs(coupes, "a")[0]
    assert entetes[1].endswith("écart au sol (m)") and entetes[3].endswith("écart à sa pente d'ensemble (m)")
    assert cmp_.sans_les_masquees(coupes) == ""
    coupes[0].visible = False
    assert cmp_.sans_les_masquees(coupes) == " (sans la coupe masquée)"
    coupes[1].visible = False
    assert cmp_.sans_les_masquees(coupes) == " (sans les 2 coupes masquées)"


def test_les_traits_exportes_ont_une_colonne_par_mesure():
    """Il en manquait : les suivantes étaient décalées, l'irrégularité du sol lue comme une largeur."""
    import re

    source = (Path(__file__).resolve().parents[2] / "src" / "ui" / "coupe_ecritures.py").read_text(encoding="utf-8")
    champs = re.findall(r'\("(\w+)", "(?:réel|texte)"\)', source.split("def ecrire_les_traits")[1].split("memoire =")[0])
    assert len(champs) == len(cmp_.COLONNES_MESURES) + 2 and champs[-2:] == ["couleur", "mesure_demandee"]
    for nom, colonne in zip(champs, cmp_.COLONNES_MESURES):
        assert nom.split("_")[0][:4] in colonne.lower().replace("é", "e").replace("°", "") or nom in ("numero", "nom", "marge_volume_m3", "pris_ou"), (nom, colonne)


def test_le_nuage_d_une_coupe_suit_sa_courbe():
    """Retour de l'utilisateur (2026-12-22) : les points sol ne se montraient que pour la coupe affichée. Un point
    posé sur le terrain reste sur la courbe, quels que soient l'alignement et le retrait de la pente."""
    p = _bosse(12)
    p.sol = [90.0 + 0.1 * d for d in p.distances]                  # une pente à retirer
    nuage = [(d, z) for d, z in zip(p.distances, p.altitudes)]
    for cale in ("a", "structure", "extreme"):
        for ecarts in (True, False):
            for (x, v), (xs, vs) in zip(cmp_.nuage_aligne(p, nuage, cale, ecarts), cmp_.serie(p, cale, ecarts)):
                assert (x, v) == (pytest.approx(xs), pytest.approx(vs))
    p.sol = None
    assert [v for _x, v in cmp_.nuage_aligne(p, nuage, "a", True)] == pytest.approx([v for _x, v in cmp_.serie(p, "a", True)])
    assert cmp_.nuage_aligne(p, [], "a", True) == []


def test_ce_qu_un_objet_choisi_apporte():
    """Retour de l'utilisateur (2026-12-22) : comparer les axes de plusieurs objets sans passer par « Suivante »."""
    assert [cmp_.rangs_pris(p, 2, False) for p, _l in cmp_.COUPES_PRISES] == [[0], [1], [0, 1]]
    assert [cmp_.rangs_pris(p, 3, True) for p, _l in cmp_.COUPES_PRISES] == [[1], [1], [0, 1, 2]]
    assert cmp_.rangs_pris("petit", 1, False) == [0] and cmp_.rangs_pris("grand", 0, False) == []


def test_a_l_etroit_l_etiquette_garde_ce_qui_distingue_la_coupe():
    p = _bosse(20)
    assert cmp_.Coupe("Dépressions circulaires grandes n° 3 · Grand axe", p, [], style=4).libelle_court == "5 · n° 3 · Grand axe"
    assert cmp_.Coupe("Trait 2", p, [], style=1).libelle_court == "2 · Trait 2"


def test_a_l_etroit_deux_objets_de_couches_differentes_se_distinguent():
    """Un tumulus n° 1, une charbonnière n° 1 et un enclos n° 1 comparés : trois étiquettes « n° 1 · Gr… »."""
    p = _bosse(20)
    noms = ("Tumulus n° 1 · Grand axe", "Enclos n° 1 · Grand axe", "Trait 2")
    melees = [cmp_.Coupe(n, p, [], style=i) for i, n in enumerate(noms)]
    assert cmp_.noms_a_l_etroit(melees) == ["1 · n° 1 Tumulus · Grand axe", "2 · n° 1 Enclos · Grand axe", "3 · Trait 2"]
    melees[2] = cmp_.Coupe("Enclos n° 1 · Petit axe", p, [], style=2)
    assert cmp_.noms_a_l_etroit(melees)[1:] == ["2 · n° 1 · Grand axe · Enclos", "3 · n° 1 · Petit axe · Enclos"]
    longues = [cmp_.Coupe(f"{n} n° 1 · Grand axe", p, [], style=i) for i, n in enumerate(("Talus nord", "Talus sud", "depressions_circulaires"))]
    assert cmp_.noms_a_l_etroit(longues)[1] == "2 · n° 1 Talus sud · Grand axe"
    assert cmp_.noms_a_l_etroit(longues[1:])[1] == "3 · n° 1 depressions · Grand axe"
    melees[2] = cmp_.Coupe("Trait 2", p, [], style=2)
    assert cmp_.noms_a_l_etroit([melees[0], melees[2]]) == ["1 · n° 1 · Grand axe", "3 · Trait 2"]


def test_une_hauteur_dans_le_bruit_est_dite_dans_la_copie_et_les_fichiers():
    """L'écran l'écrit en gris ; la copie, le classeur et la couche ne le disaient pas."""
    fort, faible = cmp_.mesures_en_texte(_coupes(_bosse(20), _bosse(20, hauteur=0.05)))
    assert cmp_.HAUTEUR_DANS_LE_BRUIT not in fort[-1] and faible[-1].endswith(cmp_.HAUTEUR_DANS_LE_BRUIT)


def _proposition(styles=(None, None), habituelles=(0,), pleine=False):
    noms = ("Grand axe", "Petit axe", "Aux trois quarts")
    return cmp_.Proposition("Tumulus n° 3", tuple(cmp_.CoupeProposee(i, noms[i], ((0.0, 0.0), (1.0, 1.0)), s) for i, s in enumerate(styles)),
                            habituelles, pleine)


def test_choisir_sur_la_carte_le_trait_vise_ou_la_coupe_habituelle():
    """Question de l'utilisateur (2026-12-23) : la coupe prise au clic n'est pas toujours la bonne."""
    p = _proposition()
    assert p.viser([30, 25]).rangs == (0,)              # dans l'objet, loin des traits : l'habituelle
    assert p.viser([30, 3]).rangs == (1,)               # sur l'autre trait : lui
    assert p.viser([4, 1]).rangs == (0,)                # au croisement : l'habituelle
    assert p.viser([30, 3]).texte == "Ajouter : Petit axe\nTumulus n° 3"


def test_recliquer_un_objet_le_retire_meme_pris_par_son_autre_axe():
    p = _proposition(styles=(None, 4))
    v = p.viser([1, 1])
    assert v.retire and v.rangs == (1,) and "Retirer : Petit axe (coupe 5)" in v.texte
    assert not p.viser([2, 30]).retire and p.viser([2, 30]).rangs == (0,)       # son autre trait s'ajoute


def test_un_trace_prend_la_coupe_la_plus_proche_et_une_comparaison_pleine_refuse():
    assert _proposition(styles=(None, None, None), habituelles=()).viser([90, 60, 20]).rangs == (2,)
    assert _proposition(pleine=True).viser([50, 50]).refus == cmp_.PLEINE_ICI
    assert _proposition(styles=(2, None), pleine=True).viser([50, 50]).retire         # pleine, on peut encore retirer
    assert _proposition(styles=(), habituelles=()).viser([]).refus == cmp_.SANS_TERRAIN


def test_sans_ligne_de_sol_une_coupe_comparee_perd_sa_pente_d_ensemble():
    """Ramenée à sa médiane, elle gardait 5 m de dénivelé et écrasait les autres (vu par l'utilisateur, 2026-12-23)."""
    d = [float(i) for i in range(31)]
    p = cp.Profil(distances=d, altitudes=[163.0 - 0.17 * x for x in d], dedans=[True] * 31)
    assert max(abs(v) for _d, v in cmp_.serie(p, "structure", True)) < 1e-6
    assert p.sol is None                                                     # la coupe elle-même n'a pas changé
    assert abs(cmp_.nuage_aligne(p, [(10.0, 163.0 - 1.7 + 2.0)], "a", True)[0][1] - 2.0) < 1e-6
