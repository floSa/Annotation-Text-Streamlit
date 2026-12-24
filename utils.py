import hashlib
import json
import os
import re
import threading

import pandas as pd

PREDEFINED_COLORS = [
    "blue", "orange", "green", "red", "yellow",
    "purple", "cyan", "brown", "grey", "pink", "olive"
]

# Les onglets sont des fils d'un même serveur : sans verrou, deux enregistrements
# simultanés écrivent dans le même fichier temporaire et abîment le CSV
_ECRITURE = threading.Lock()

class Conflit(OSError):
    """Le fichier a changé depuis qu'on l'a lu."""

def empreinte(path):
    """Empreinte du contenu : la date du fichier peut être conservée par une copie."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").digest()

def save_csv(df, path, attendue):
    """Remplace le fichier s'il est resté tel qu'on l'a lu ; rend sa nouvelle empreinte."""
    with _ECRITURE:
        if os.path.exists(path) and empreinte(path) != attendue:
            raise Conflit("le fichier a été modifié ailleurs depuis son chargement")
        # Écrire à côté puis remplacer : une écriture coupée n'abîme pas l'original
        cible = os.path.realpath(path)
        to_csv(df, cible + ".tmp")
        nouvelle = empreinte(cible + ".tmp")
        os.replace(cible + ".tmp", cible)
        return nouvelle

def label_color(label, connues, memoire):
    """Couleur d'un label, retenue dans le fichier `memoire` pour les prochaines ouvertures."""
    with _ECRITURE:
        try:
            with open(memoire, encoding="utf-8") as f:
                couleurs = {**json.load(f), **connues}
        except (OSError, ValueError, TypeError):
            couleurs = dict(connues)
        if label not in couleurs:
            couleurs[label] = PREDEFINED_COLORS[len(couleurs) % len(PREDEFINED_COLORS)]
        try:
            os.makedirs(os.path.dirname(memoire), exist_ok=True)
            with open(memoire + ".tmp", "w", encoding="utf-8") as f:
                json.dump(couleurs, f, ensure_ascii=False, indent=2)
            os.replace(memoire + ".tmp", memoire)
        except OSError:
            pass  # dossier en lecture seule : couleurs valables pour cette ouverture seulement
        return couleurs[label]

def load_csv(source):
    """Charge un CSV (séparateur ';') depuis un chemin ou un fichier téléversé.

    Tout est lu comme du texte pour réécrire le fichier sans altérer les autres
    colonnes (« 007 », « NA »). Lève ValueError si le fichier n'est pas exploitable :
    le charger quand même ferait perdre des données à la première sauvegarde.
    """
    options = {"sep": ";", "dtype": str, "keep_default_na": False, "encoding": "utf-8"}

    def lire(**plus):
        if hasattr(source, "seek"):
            source.seek(0)
        return pd.read_csv(source, **options, **plus)

    try:
        try:
            df = lire()
        except UnicodeDecodeError:  # CSV enregistré par Excel sous Windows
            options["encoding"] = "cp1252"
            df = lire()
    except pd.errors.EmptyDataError:
        raise ValueError("le fichier est vide.") from None
    if len(df.columns) == 1:  # colonne unique : une ligne blanche est une cellule vide
        complet = lire(skip_blank_lines=False)
        if list(complet.columns) == list(df.columns):  # sauf ligne blanche avant l'en-tête
            df = complet

    if len(df.columns) == 1 and any(sep in df.columns[0] for sep in ",\t"):
        raise ValueError("les colonnes doivent être séparées par un point-virgule.")
    if df.empty:
        raise ValueError("le fichier ne contient aucune ligne.")
    if not isinstance(df.index, pd.RangeIndex):
        raise ValueError("les lignes ont plus de valeurs que l'en-tête n'a de colonnes.")

    df = df.fillna("")
    entete = lire(header=None, nrows=1).iloc[0].fillna("").tolist()
    if "annotations" not in df.columns:
        df["annotations"] = ""
        entete.append("annotations")
    df.attrs["entete"] = entete
    for numero, val in enumerate(df["annotations"], start=1):
        try:
            annots = json.loads(val or "[]")
            if not isinstance(annots, list):
                raise TypeError
            for annot in annots:
                annot["start"] + annot["end"], annot["label"] + annot["text"]
        except (ValueError, TypeError, KeyError):
            raise ValueError(f"colonne « annotations » illisible à la ligne {numero}.") from None
    return df

def to_csv(df, cible=None):
    """Écrit avec l'en-tête d'origine : pandas renomme les colonnes en double ou sans nom."""
    return df.to_csv(cible, index=False, sep=";", header=df.attrs.get("entete", True))

def text_column(df):
    """Colonne à annoter : 'text' si elle existe, sinon la première."""
    return "text" if "text" in df.columns else df.columns[0]

def extract_unique_labels(df, annotations_column='annotations'):
    """Extrait la liste unique des labels présents dans le DataFrame."""
    unique_labels = set()
    if annotations_column in df.columns:
        for val in df[annotations_column]:
            if pd.notna(val) and val != "":
                try:
                    # Gérer le cas où c'est une string JSON ou déjà une liste
                    annots = json.loads(val) if isinstance(val, str) else val
                    if isinstance(annots, list):
                        for annot in annots:
                            if 'label' in annot:
                                unique_labels.add(annot['label'])
                except (json.JSONDecodeError, TypeError):
                    continue
    return sorted(list(unique_labels))

def find_spans(text, selection, whole_word):
    """Positions (début, fin) de la sélection dans le texte."""
    pattern = re.escape(selection)
    if whole_word:
        pattern = rf"(?<!\w){pattern}(?!\w)"
    return [m.span() for m in re.finditer(pattern, text)]

def align_tokens_with_annotations(text, annotations):
    """
    Associe chaque token à un label BIO : liste de tuples (token, tag).
    Un token appartient à la première annotation qu'il touche, même en partie :
    annoter « huile » dans « d'huile » marque le token « d'huile ».
    """
    sorted_annots = sorted(annotations, key=lambda x: x['start'])
    aligned_data = []
    previous = None

    for match in re.finditer(r"[\w']+|[^\w\s]", text):
        current = next(
            (a for a in sorted_annots if a['start'] < match.end() and match.start() < a['end']),
            None,
        )
        if current is None:
            tag = "O"
        else:
            prefix = "I" if current is previous else "B"
            tag = f"{prefix}-{'_'.join(current['label'].split())}"
        aligned_data.append((match.group(), tag))
        previous = current

    return aligned_data

def _split_tag(tag):
    """Coupe un tag 'B-LABEL' / 'I-LABEL' en (prefix, label). Retourne (None, None) si tag = 'O'."""
    if tag == "O" or "-" not in tag:
        return None, None
    prefix, label = tag.split("-", 1)
    return prefix, label


def convert_to_bilou(aligned_data):
    """
    Convertit IOB vers BILOU (Begin, Inside, Last, Outside, Unit).
    B-X seul ou suivi d'un non-I-X     -> U-X
    B-X suivi de I-X (avec même label) -> B-X
    I-X suivi de I-X (même label)      -> I-X
    I-X suivi d'autre chose            -> L-X
    """
    bilou_data = []
    count = len(aligned_data)

    for i in range(count):
        token, tag = aligned_data[i]

        if tag == "O":
            bilou_data.append((token, "O"))
            continue

        prefix, label = _split_tag(tag)
        next_tag = aligned_data[i + 1][1] if i + 1 < count else "O"
        next_prefix, next_label = _split_tag(next_tag)

        # On ne continue une entité que si le prochain token est I- du MÊME label
        continues = next_prefix == "I" and next_label == label

        if prefix == "B":
            bilou_data.append((token, f"B-{label}" if continues else f"U-{label}"))
        elif prefix == "I":
            bilou_data.append((token, f"I-{label}" if continues else f"L-{label}"))
        else:
            bilou_data.append((token, tag))

    return bilou_data

def export_to_conll(df, format_type="IOB"):
    """Génère une string format CoNLL (un token par ligne)."""
    output = []
    
    for idx, row in df.iterrows():
        text = str(row[text_column(df)])
        annotations = []
        
        # Récup annotations
        val = row.get('annotations', [])
        if isinstance(val, str):
            try:
                annotations = json.loads(val)
            except json.JSONDecodeError:
                annotations = []
        elif isinstance(val, list):
            annotations = val

        aligned = align_tokens_with_annotations(text, annotations)

        if format_type == "BILOU":
            final_data = convert_to_bilou(aligned)
        else:
            final_data = aligned  # Default IOB
            
        for token, tag in final_data:
            output.append(f"{token} {tag}")
        output.append("") # Ligne vide entre les phrases
        
    return "\n".join(output)

def export_json_span(df):
    """Export simple JSON (format natif)."""
    results = []
    for idx, row in df.iterrows():
        text = str(row[text_column(df)])
        val = row.get('annotations', [])
        if isinstance(val, str):
            try:
                annotations = json.loads(val)
            except json.JSONDecodeError:
                annotations = []
        else:
            annotations = val

        results.append({
            "text": text,
            "annotations": annotations
        })
    return json.dumps(results, indent=2, ensure_ascii=False)
