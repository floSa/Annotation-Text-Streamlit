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
