"""Tests de l'application, écran compris (streamlit.testing).

Lancer : uv run --with-requirements requirements.txt --with pytest pytest
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import utils

APP = str(Path(__file__).with_name("app.py"))


@pytest.fixture
def ouvrir(tmp_path, monkeypatch):
    """Dépose un CSV dans un data/ temporaire et le charge à l'écran."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()

    def _ouvrir(contenu):
        brut = contenu if isinstance(contenu, bytes) else contenu.encode()
        chemin = tmp_path / "data" / "essai.csv"
        chemin.write_bytes(brut)
        ecran = AppTest.from_file(APP, default_timeout=30).run()
        cliquer(ecran, "Charger ce fichier")
        return ecran, chemin

    return _ouvrir


def cliquer(ecran, libelle):
    next(b for b in ecran.button if b.label == libelle).click().run()


def annoter(ecran, texte, label):
    if label not in ecran.session_state.labels:
        next(t for t in ecran.text_input if t.label == "Nouveau label").input(label)
        cliquer(ecran, "Ajouter")
    next(t for t in ecran.text_input if t.label == "Selection").input(texte)
    cliquer(ecran, "Valider")


def test_couleurs_des_labels_stables_d_une_ouverture_a_l_autre(ouvrir):
    ecran, _ = ouvrir("text\nsel poivre\n")
    annoter(ecran, "sel", "ZZZ")  # créé en premier, mais trié en dernier à la réouverture
    cliquer(ecran, "Ajouter")
    next(t for t in ecran.text_input if t.label == "Nouveau label").input("AAA")
    cliquer(ecran, "Ajouter")
    next(t for t in ecran.selectbox if "AAA" in t.options).select("AAA")
    next(t for t in ecran.text_input if t.label == "Selection").input("poivre")
    cliquer(ecran, "Valider")
    avant = dict(ecran.session_state.labels)
    assert len(set(avant.values())) == 2

    rouvert = AppTest.from_file(APP, default_timeout=30).run()
    cliquer(rouvert, "Charger ce fichier")
    assert dict(rouvert.session_state.labels) == avant


@pytest.mark.parametrize("abime", ["{", "[1]", None])
def test_memoire_des_couleurs_illisible_ou_non_inscriptible(tmp_path, abime):
    memoire = tmp_path / "data" / ".couleurs.json"
    memoire.parent.mkdir()
    if abime:
        memoire.write_text(abime)
    else:
        memoire.mkdir()  # impossible à écrire
    connues = {}
    for label in ("A", "B"):
        connues[label] = utils.label_color(label, connues, str(memoire))
    assert connues["A"] != connues["B"]


def test_colonne_text_pas_en_premier(ouvrir):
    ecran, _ = ouvrir("id;text\n1;du sel fin\n2;du poivre\n")
    annoter(ecran, "sel", "ING")

    df = ecran.session_state.df
    spans = json.loads(utils.export_json_span(df))
    assert spans[0]["text"] == "du sel fin"
    assert spans[0]["annotations"] == [{"start": 3, "end": 6, "label": "ING", "text": "sel"}]
    assert utils.export_to_conll(df) == "du O\nsel B-ING\nfin O\n\ndu O\npoivre O\n"


def test_fichier_windows_et_valeurs_gardees_telles_quelles(ouvrir):
    ecran, chemin = ouvrir("text;code\ncafé sel;007\nNA;\n".encode("cp1252"))
    assert not ecran.exception
    annoter(ecran, "sel", "ING")
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    assert lignes[1].startswith("café sel;007;")
    assert lignes[2] == "NA;;"


@pytest.mark.parametrize("encodage", ["utf-8", "utf-8-sig", "cp1252"])
def test_colonnes_en_double_ou_sans_nom_gardent_leur_nom(ouvrir, encodage):
    ecran, chemin = ouvrir("text;text;é;é;\nsel;x;a;b;\n".encode(encodage))
    annoter(ecran, "sel", "ING")
    entete = "text;text;é;é;;annotations"
    assert chemin.read_text(encoding="utf-8").splitlines()[0] == entete
    assert utils.to_csv(ecran.session_state.df).splitlines()[0] == entete


def test_colonne_unique_les_cellules_vides_restent_des_lignes(ouvrir):
    ecran, chemin = ouvrir("text\nsel\n\npoivre\n")
    annoter(ecran, "sel", "ING")
    assert utils.load_csv(chemin)["text"].tolist() == ["sel", "", "poivre"]


def test_ligne_blanche_avant_l_entete_ignoree(ouvrir):
    ecran, _ = ouvrir("\ntext\nsel\n")
    assert ecran.session_state.df["text"].tolist() == ["sel"]


def test_fichier_utf8_avec_bom(ouvrir):
    ecran, _ = ouvrir("text;id\ncafé;1\n".encode("utf-8-sig"))
    assert list(ecran.session_state.df.columns) == ["text", "id", "annotations"]


@pytest.mark.parametrize("contenu, message", [
    ("", "vide"),
    ("text\n", "aucune ligne"),
    ("text,id\nsel,1\n", "point-virgule"),
    ("text\nsel;1\npoivre;2\n", "plus de valeurs"),
    ('text;annotations\nsel;[{"start"\n', "ligne 1"),
    ('text;annotations\nsel;{"a": 1}\n', "ligne 1"),
    ("text;annotations\npoivre;\nsel;{}\n", "ligne 2"),
])
def test_fichier_illisible_refuse_sans_le_modifier(ouvrir, contenu, message):
    ecran, chemin = ouvrir(contenu)
    assert not ecran.exception
    assert message in ecran.error[0].value
    assert ecran.session_state.df is None
    assert chemin.read_text() == contenu


def test_echec_de_sauvegarde_reste_affiche(ouvrir):
    ecran, chemin = ouvrir("text\nsel\npoivre\n")
    chemin.parent.chmod(0o555)
    chemin.chmod(0o444)
    try:
        annoter(ecran, "sel", "ING")
        assert "non enregistrées" in ecran.error[0].value
        cliquer(ecran, "➡️")
        assert "non enregistrées" in ecran.error[0].value
        assert chemin.read_text() == "text\nsel\npoivre\n"
    finally:
        chemin.parent.chmod(0o755)
    cliquer(ecran, "Réessayer l'enregistrement")
    assert not ecran.error
    assert "ING" in chemin.read_text()


def test_naviguer_ne_reecrit_pas_le_fichier(ouvrir):
    ecran, chemin = ouvrir("text\nsel\npoivre\n")
    cliquer(ecran, "➡️")
    assert chemin.read_text() == "text\nsel\npoivre\n"


def test_fichier_modifie_ailleurs_pas_ecrase(ouvrir):
    ecran, chemin = ouvrir("text\nsel\npoivre\n")
    chemin.write_text("text\nautre contenu\n")
    annoter(ecran, "sel", "ING")
    assert "modifié ailleurs" in ecran.error[0].value
    assert chemin.read_text() == "text\nautre contenu\n"


def test_conflit_enregistrer_dans_une_copie_sans_rien_perdre(ouvrir):
    ecran, chemin = ouvrir("text\nsel\npoivre\n")
    deja_la = chemin.with_name("essai-annote.csv")
    deja_la.write_text("text\nancienne copie\n")
    annoter(ecran, "sel", "ING")
    ailleurs = chemin.read_text() + "ajout ailleurs;\n"
    chemin.write_text(ailleurs)
    cliquer(ecran, "➡️")
    annoter(ecran, "poivre", "ING")
    assert "modifié ailleurs" in ecran.error[0].value

    cliquer(ecran, "Enregistrer dans une copie")
    copie = chemin.with_name("essai-annote-2.csv")
    assert not ecran.error
    assert "essai-annote-2.csv" in ecran.success[0].value
    assert chemin.read_text() == ailleurs
    assert deja_la.read_text() == "text\nancienne copie\n"
    assert [len(a) > 0 for a in utils.load_csv(copie)["annotations"].map(json.loads)] == [True, True]

    annoter(ecran, "oivr", "ING")  # la suite s'enregistre dans la copie
    assert not ecran.error
    assert "oivr" in copie.read_text()
    assert chemin.read_text() == ailleurs


def test_changer_de_fichier_ne_jette_pas_le_non_enregistre(ouvrir):
    ecran, chemin = ouvrir("text\nsel\n")
    chemin.write_text("text\nautre contenu\n")
    annoter(ecran, "sel", "ING")
    changer = lambda: next(b for b in ecran.button if b.label == "🔄 Changer de fichier")
    assert changer().disabled
    ecran.sidebar.checkbox[0].check().run()
    changer().click().run()
    assert ecran.session_state.df is None


def test_fichier_televerse_non_exporte_demande_confirmation(ouvrir):
    ecran, _ = ouvrir("text\nsel\npoivre\n")
    ecran.session_state.current_file_path = None  # comme un fichier téléversé
    changer = lambda: next(b for b in ecran.button if b.label == "🔄 Changer de fichier")
    ecran.run()
    assert not changer().disabled and not ecran.sidebar.checkbox
    annoter(ecran, "sel", "ING")
    assert changer().disabled
    assert "non exportées" in ecran.sidebar.checkbox[0].label
    ecran.sidebar.checkbox[0].check().run()
    changer().click().run()
    assert ecran.session_state.df is None


def test_modification_ailleurs_vue_meme_si_la_date_ne_change_pas(ouvrir):
    ecran, chemin = ouvrir("text\nsel\n")
    avant = chemin.stat()
    chemin.write_text("text\nautre contenu\n")
    os.utime(chemin, ns=(avant.st_atime_ns, avant.st_mtime_ns))  # comme cp -p
    annoter(ecran, "sel", "ING")
    assert "modifié ailleurs" in ecran.error[0].value
    assert chemin.read_text() == "text\nautre contenu\n"


def test_fichier_redate_sans_changement_reste_enregistrable(ouvrir):
    ecran, chemin = ouvrir("text\nsel\n")
    os.utime(chemin, ns=(0, 0))
    annoter(ecran, "sel", "ING")
    assert not ecran.error
    assert "ING" in chemin.read_text()


def test_ecriture_interrompue_laisse_le_fichier_intact(ouvrir, monkeypatch):
    import pandas as pd

    def ecriture_coupee(self, cible, **_):
        Path(cible).write_text("text\nse")
        raise OSError("disque plein")

    ecran, chemin = ouvrir("text\nsel\n")
    monkeypatch.setattr(pd.DataFrame, "to_csv", ecriture_coupee)
    annoter(ecran, "sel", "ING")
    assert "disque plein" in ecran.error[0].value
    assert chemin.read_text() == "text\nsel\n"


def test_deux_onglets_qui_enregistrent_en_meme_temps(tmp_path, monkeypatch):
    chemin = tmp_path / "essai.csv"
    chemin.write_text("text\nsel\n")
    lu = utils.empreinte(chemin)
    ecrire = utils.to_csv

    def ecriture_lente(df, cible):
        time.sleep(0.2)
        ecrire(df, cible)

    monkeypatch.setattr(utils, "to_csv", ecriture_lente)
    with ThreadPoolExecutor() as onglets:
        envois = [onglets.submit(utils.save_csv, utils.load_csv(chemin), chemin, lu)
                  for _ in range(2)]
    erreurs = [e.exception() for e in envois]
    assert sorted(type(e).__name__ for e in erreurs) == ["Conflit", "NoneType"]
    assert utils.load_csv(chemin)["text"].tolist() == ["sel"]


def aligner(texte, *spans):
    return utils.align_tokens_with_annotations(
        texte, [{"start": s, "end": e, "label": lab} for s, e, lab in spans])


def test_export_garde_les_annotations_qui_coupent_un_mot():
    # « huile » dans « d'huile », puis une sélection commençant par une espace
    assert aligner("d'huile de Paris", (2, 7, "ING"), (10, 16, "LOC")) == [
        ("d'huile", "B-ING"), ("de", "O"), ("Paris", "B-LOC")]


def test_export_entites_voisines_et_bilou():
    tags = aligner("sel gros Paris", (0, 8, "ING"), (9, 14, "ING"))
    assert [t for _, t in tags] == ["B-ING", "I-ING", "B-ING"]
    assert [t for _, t in utils.convert_to_bilou(tags)] == ["B-ING", "L-ING", "U-ING"]


def test_export_garde_toute_la_ponctuation_et_un_label_en_un_mot():
    assert aligner("a-b (5 %)", (7, 8, "taux fixe")) == [
        ("a", "O"), ("-", "O"), ("b", "O"), ("(", "O"), ("5", "O"),
        ("%", "B-taux_fixe"), (")", "O")]


def test_annoter_un_mot_ne_touche_pas_les_mots_qui_le_contiennent(ouvrir):
    ecran, _ = ouvrir("text\nsel selon sel\nselle\n")
    annoter(ecran, "sel ", "ING")
    spans = {i: [(a["start"], a["end"]) for a in annots]
             for i, annots in ecran.session_state.annotations.items()}
    assert spans == {0: [(0, 3), (10, 13)], 1: []}
    annoter(ecran, "elo", "BOUT")  # morceau de mot choisi exprès : toujours possible
    assert (5, 8) in [(a["start"], a["end"]) for a in ecran.session_state.annotations[0]]


def test_reannoter_un_mot_deja_annote_avec_une_espace_ne_le_double_pas(ouvrir):
    """Les fichiers déjà annotés contiennent des sélections du type « huile » + espace."""
    ancienne = {"start": 2, "end": 8, "label": "ING", "text": "huile "}
    cellule = json.dumps([ancienne]).replace('"', '""')
    ecran, _ = ouvrir(f'text;annotations\nd\'huile de lin;"{cellule}"\nhuile;\n')
    annoter(ecran, "huile ", "ING")
    assert ecran.session_state.annotations[0] == [ancienne]
    assert len(ecran.session_state.annotations[1]) == 1


def test_export_csv_annote(ouvrir):
    ecran, _ = ouvrir("text\nsel\n")
    annoter(ecran, "sel", "ING")
    ecran.sidebar.selectbox[0].select("CSV annoté")
    cliquer(ecran, "Générer l'export")
    assert not ecran.exception
    assert ecran.get("download_button")
