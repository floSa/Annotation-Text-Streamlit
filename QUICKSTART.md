# Quickstart

Démarrer l'annotation avec Docker (le premier lancement construit l'image).

## 1. Démarrer le serveur

Dans le terminal, à la racine du projet :

```bash
docker compose up --build
```

## 2. Accéder à l'interface

Ouvrir [http://localhost:8501](http://localhost:8501) dans le navigateur.

## 3. Annoter

1.  Choisir un fichier de `data/` (un exemple est fourni) et cliquer sur **Charger ce fichier**. Les annotations sont enregistrées dans ce fichier même.
2.  Créer un label (ex: `TEST`) dans le panneau de droite, puis cliquer sur **Ajouter**.
3.  Copier un mot du texte affiché dans le champ de saisie.
4.  Choisir le label et cliquer sur **Valider**.
