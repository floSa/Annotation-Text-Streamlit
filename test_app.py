"""Tests de l'application, écran compris (streamlit.testing).

Lancer : uv run --with-requirements requirements.txt --with pytest pytest
"""
import json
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
