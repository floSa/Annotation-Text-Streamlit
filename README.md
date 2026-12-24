# Service d'Annotation de Texte

Application Streamlit simple et efficace pour l'annotation de texte (NER - Named Entity Recognition) à partir de fichiers CSV.

![Démo de l'application](demo.gif)

## Fonctionnalités

*   Chargement d'un CSV du dossier `data/` ou téléversé.
*   Interface d'annotation intuitive avec surlignage coloré.
*   Gestion dynamique des labels.
*   Application globale des annotations (annoter une fois, appliquer partout).
*   Sauvegarde automatique des annotations dans le fichier source.
*   Export JSON (spans), IOB, BILOU et CSV annoté.

## Prérequis

*   [Docker](https://www.docker.com/) et [Docker Compose](https://docs.docker.com/compose/)
*   Ou [uv](https://docs.astral.sh/uv/) pour une exécution locale (Python 3.12 ou plus récent)

## Installation et Lancement

### Via Docker (Recommandé)

1.  Cloner ce dépôt.
2.  Lancer le service :
    ```bash
    docker compose up --build
    ```
3.  Accéder à l'application dans le navigateur : [http://localhost:8501](http://localhost:8501)

L'application n'a pas de mot de passe et `docker-compose.yml` publie le port sur toutes les interfaces : remplacer `8501:8501` par `127.0.0.1:8501:8501` pour le réserver à la machine.

### En local (Sans Docker)

```bash
uv run --python 3.12 --with-requirements requirements.txt streamlit run app.py
```

### Tests

```bash
uv run --python 3.12 --with-requirements requirements.txt --with pytest pytest
```

## Format du fichier

*   CSV séparé par des points-virgules, avec une ligne d'en-tête.
*   Le texte à annoter est lu dans la colonne `text` ou, si elle n'existe pas, dans la première colonne.
*   Encodage UTF-8 ou Windows (cp1252). Le fichier est toujours réenregistré en UTF-8.
*   La colonne `annotations` est ajoutée par l'application. Si elle est abîmée, le fichier est refusé et reste intact.
*   La couleur de chaque label est retenue dans `data/.couleurs.json`, pour rester la même à la réouverture.

## Utilisation

1.  **Charger un fichier** : en choisir un dans `data/`, ou en téléverser un.
2.  **Créer des labels** : dans le panneau de droite (ex : "ORG", "PERS", "LOC").
3.  **Annoter** : copier-coller un extrait du texte dans le champ de saisie, choisir un label, cliquer sur "Valider".
    L'annotation s'applique à toutes les lignes du fichier, sur les mots entiers : "sel" ne marque pas "selon" (sauf si l'extrait choisi n'est qu'un morceau de mot sur la ligne affichée). Les majuscules comptent.
    Le bouton ❌ retire une annotation de la ligne affichée seulement.
4.  **Naviguer** : boutons ⬅️ et ➡️.
5.  **Sauvegarde** : chaque ajout ou suppression est enregistré aussitôt dans le fichier de `data/`.
    Un fichier téléversé n'est pas enregistré : exporter le "CSV annoté" avant de quitter.
    Tant que les dernières annotations n'ont pas été téléchargées, "Changer de fichier" demande de cocher l'abandon (fermer l'onglet, en revanche, ne prévient pas).
    Si le fichier a été modifié ailleurs entre-temps, il n'est pas écrasé : "Enregistrer dans une copie" écrit les annotations dans un nouveau fichier `-annote.csv`, sur lequel le travail continue.
6.  **Exporter** : dans le panneau de gauche, choisir un format, cliquer sur "Générer l'export" puis "Télécharger".
    En IOB et BILOU, un mot annoté en partie est marqué en entier, et les espaces d'un label deviennent des `_`.

En Docker, `data/` doit appartenir à l'utilisateur 1000 (le premier utilisateur sous Linux et WSL). Sinon, l'application affiche "Annotations non enregistrées".

## Structure du Projet

*   `app.py` : Code principal de l'application Streamlit.
*   `utils.py` : Lecture et enregistrement des CSV, couleurs des labels, exports.
*   `test_app.py` : Tests.
*   `data/` : Dossier contenant les fichiers CSV à annoter.
*   `Dockerfile`, `docker-compose.yml` : Configuration Docker.
