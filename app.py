import hashlib
import html
import json
import os

import streamlit as st
from annotated_text import annotated_text

import utils

# Configuration
st.set_page_config(
    page_title="App Annotation",
    page_icon="✏️",
    layout="wide"
)

def init_session_state():
    if 'df' not in st.session_state:
        st.session_state.df = None
    if 'current_index' not in st.session_state:
        st.session_state.current_index = 0
    if 'labels' not in st.session_state:
        st.session_state.labels = {}
    if 'annotations' not in st.session_state:
        st.session_state.annotations = {}
    if 'label_color_index' not in st.session_state:
        st.session_state.label_color_index = 0
    if 'current_file_path' not in st.session_state:
        st.session_state.current_file_path = None

def couleur_texte(fond):
    """Texte noir sur les fonds clairs, blanc sur les autres."""
    return "black" if fond in ("orange", "yellow", "cyan", "pink", "#CCCCCC") else "white"

def get_next_color():
    color = utils.PREDEFINED_COLORS[st.session_state.label_color_index % len(utils.PREDEFINED_COLORS)]
    st.session_state.label_color_index += 1
    return color

def empreinte(path):
    """Empreinte du contenu : la date du fichier peut être conservée par une copie."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").digest()

def save_current_state():
    """Reporte les annotations dans le tableau, puis dans le fichier s'il y en a un.

    L'échec est gardé en session : un simple st.error serait effacé par st.rerun().
    """
    df = st.session_state.df
    df['annotations'] = [
        json.dumps(annots) if annots else ""
        for annots in (st.session_state.annotations.get(idx, []) for idx in range(len(df)))
    ]

    path = st.session_state.current_file_path
    st.session_state.save_error = None
    st.session_state.save_conflict = False
    if not path:
        return
    try:
        if os.path.exists(path) and empreinte(path) != st.session_state.file_hash:
            st.session_state.save_conflict = True
            raise OSError("le fichier a été modifié ailleurs depuis son chargement")
        # Écrire à côté puis remplacer : une écriture coupée n'abîme pas l'original
        cible = os.path.realpath(path)
        utils.to_csv(df, cible + ".tmp")
        ecrit = empreinte(cible + ".tmp")
        os.replace(cible + ".tmp", cible)
        st.session_state.file_hash = ecrit
    except OSError as e:
        st.session_state.save_error = str(e)

def save_copy():
    """Conflit : écrit le tableau annoté sous un nom libre, sans toucher à l'original."""
    racine, ext = os.path.splitext(st.session_state.current_file_path)
    copie, numero = f"{racine}-annote{ext}", 1
    while os.path.lexists(copie):
        numero += 1
        copie = f"{racine}-annote-{numero}{ext}"
    st.session_state.current_file_path = copie
    save_current_state()
    if not st.session_state.save_error:
        st.session_state.message = (
            f"Annotations enregistrées dans {os.path.basename(copie)}. "
            "Le fichier modifié ailleurs est resté intact.")

def load_file_logic(source, path=None):
    """Charge un fichier (chemin ou upload) ; s'il est illisible, le dit et ne charge rien."""
    try:
        st.session_state.file_hash = empreinte(path) if path else None
        df = utils.load_csv(source)
    except (ValueError, OSError) as e:
        st.error(f"Fichier non chargé : {e}")
        return
    st.session_state.df = df
    st.session_state.current_file_path = path
    st.session_state.current_index = 0
    st.session_state.save_error = None
    st.session_state.annotations = {
        idx: json.loads(val or "[]") for idx, val in enumerate(df['annotations'])
    }

    # Extraction AUTO des labels
    extracted = utils.extract_unique_labels(st.session_state.df)
    for label in extracted:
        if label not in st.session_state.labels:
            st.session_state.labels[label] = get_next_color()
    st.rerun()

def create_annotated_text_view(text, annotations):
    if not annotations:
        return [text]
    valid_annotations = [a for a in annotations if a['end'] <= len(text)]
    sorted_annotations = sorted(valid_annotations, key=lambda x: x['start'])
    
    result = []
    current_pos = 0
    for annotation in sorted_annotations:
        start, end, label = annotation['start'], annotation['end'], annotation['label']
        if start < current_pos: continue
        color = st.session_state.labels.get(label, "#CCCCCC")
        if current_pos < start:
            result.append(text[current_pos:start])
        result.append((text[start:end], label, color, couleur_texte(color)))
        current_pos = end
    if current_pos < len(text):
        result.append(text[current_pos:])
    return result

def main():
    init_session_state()

    # --- LANDING PAGE (Si aucun dossier chargé) ---
    if st.session_state.df is None:
        st.markdown("<h1 style='text-align: center;'>Annotation Tool 🚀</h1>", unsafe_allow_html=True)
        st.markdown("<p style='text-align: center;'>Charger un fichier pour commencer.</p>", unsafe_allow_html=True)
        
        col_c1, col_c2, col_c3 = st.columns([1, 2, 1])
        with col_c2:
             # Tabs pour choisir la méthode de chargement (Landing)
            tab1, tab2 = st.tabs(["📂 Fichiers Locaux (data/)", "📤 Upload"])
            
            with tab1:
                data_dir = "data"
                os.makedirs(data_dir, exist_ok=True)
                files = sorted(f for f in os.listdir(data_dir) if f.endswith(".csv"))
                if files:
                    selected_file = st.selectbox("Choisir un fichier", files, label_visibility="collapsed")
                    if st.button("Charger ce fichier", width="stretch"):
                         path = os.path.join(data_dir, selected_file)
                         load_file_logic(path, path)
                else:
                    st.info("Aucun fichier CSV dans ./data")

            with tab2:
                upl = st.file_uploader("Glisser un fichier CSV", type="csv")
                if upl:
                    if st.button("Charger l'upload", width="stretch"):
                        load_file_logic(upl) # Pas de path pour upload
        return # STOP ici si pas de fichier

    # --- MAIN APP (Si fichier chargé) ---

    if "message" in st.session_state:
        st.success(st.session_state.pop("message"))

    if st.session_state.save_error:
        st.error(f"Annotations non enregistrées : {st.session_state.save_error}")
        # En conflit, réessayer échouerait toujours et forcer écraserait l'autre version
        if st.session_state.save_conflict:
            if st.button("Enregistrer dans une copie"):
                save_copy()
                st.rerun()
        elif st.button("Réessayer l'enregistrement"):
            save_current_state()
            st.rerun()

    # SIDEBAR : Gestion Fichier & Exports
    with st.sidebar:
        st.markdown(f"### 📄 {os.path.basename(st.session_state.current_file_path) if st.session_state.current_file_path else 'Fichier temporaire'}")
        
        if not st.session_state.current_file_path:
            st.warning("Fichier téléversé : rien n'est enregistré. Exporter le CSV annoté avant de quitter.")

        non_enregistre = bool(st.session_state.save_error)
        abandon = non_enregistre and st.checkbox("Abandonner les annotations non enregistrées")
        if st.button("🔄 Changer de fichier", disabled=non_enregistre and not abandon):
            st.session_state.df = None
            st.rerun()
            
        st.markdown("---")
        st.subheader("Export")
        export_format = st.selectbox("Format", ["Span (JSON)", "IOB (CoNLL)", "BILOU (CoNLL)", "CSV annoté"])
        
        if st.button("Générer l'export"):
            if "Span" in export_format:
                data_str = utils.export_json_span(st.session_state.df)
                file_name = "export_span.json"
                mime = "application/json"
            elif "IOB" in export_format:
                data_str = utils.export_to_conll(st.session_state.df, "IOB")
                file_name = "export_iob.txt"
                mime = "text/plain"
            elif "BILOU" in export_format:
                data_str = utils.export_to_conll(st.session_state.df, "BILOU")
                file_name = "export_bilou.txt"
                mime = "text/plain"
            else:
                data_str = utils.to_csv(st.session_state.df)
                file_name = "export_annotations.csv"
                mime = "text/csv"
            
            st.download_button("⬇️ Télécharger", data_str, file_name=file_name, mime=mime)


    # LAYOUT : Colonne Gauche (Annotation) | Colonne Droite (Labels)
    col_main, col_labels = st.columns([3, 1])

    # --- COLONNE DROITE : LABELS ---
    with col_labels:
        st.subheader("🏷️ Labels")
        
        # Liste des labels (label échappé pour éviter XSS si saisie de balises)
        for label, color in st.session_state.labels.items():
            safe_label = html.escape(label)
            safe_color = html.escape(color)
            st.markdown(
                f"<div style='background-color: {safe_color}; padding: 5px; border-radius: 4px; "
                f"color: {couleur_texte(color)}; text-align: center; margin-bottom: 5px; font-size: 0.9em;'>{safe_label}</div>",
                unsafe_allow_html=True
            )
            
        st.write("---")
        new_label = st.text_input("Nouveau label", label_visibility="collapsed", placeholder="Nouveau label...")
        if st.button("Ajouter", width="stretch"):
            if new_label and new_label not in st.session_state.labels:
                st.session_state.labels[new_label] = get_next_color()
                st.rerun()

    # --- COLONNE PRINCIPALE : TEXTE & WORKSPACE ---
    with col_main:
        total_lines = len(st.session_state.df)
        
        # Navigation
        c1, c2, c3 = st.columns([1, 4, 1])
        if c1.button("⬅️", width="stretch"):
             if st.session_state.current_index > 0:
                 st.session_state.current_index -= 1
                 st.rerun()
        
        c2.markdown(f"<div style='text-align: center; padding-top: 5px;'>Ligne <b>{st.session_state.current_index + 1}</b> / {total_lines}</div>", unsafe_allow_html=True)
        
        if c3.button("➡️", width="stretch"):
             if st.session_state.current_index < total_lines - 1:
                 st.session_state.current_index += 1
                 st.rerun()

        # Affichage Texte
        try:
            current_row = st.session_state.df.iloc[st.session_state.current_index]
            current_text = str(current_row[utils.text_column(st.session_state.df)])
        except (IndexError, KeyError) as e:
            st.warning(f"Impossible de charger la ligne courante : {e}")
            current_text = ""

        current_annotations = st.session_state.annotations.get(st.session_state.current_index, [])

        # Zone Interaction (INPUT) - MOVED UP
        st.write("")
        with st.container(border=True):
            st.caption("Sélectionner du texte et un label")
            c_sel_text, c_sel_lbl, c_act = st.columns([3, 2, 1])
            
            sel_text = c_sel_text.text_input("Selection", placeholder="Copier-coller le texte...", label_visibility="collapsed")
            
            opts = list(st.session_state.labels.keys())
            sel_lbl = c_sel_lbl.selectbox("Label", opts if opts else [], label_visibility="collapsed", disabled=not opts)
            
            if c_act.button("Valider", type="primary", width="stretch", disabled=not opts):
                 sel_text = sel_text.strip()
                 if sel_text and sel_lbl and sel_text in current_text:
                     # Appliqué à toutes les lignes, sur des mots entiers (« sel » ne marque pas
                     # « selon »), sauf si la sélection est elle-même un morceau de mot
                     whole_word = bool(utils.find_spans(current_text, sel_text, True))
                     count = 0
                     for idx, txt_val in enumerate(st.session_state.df[utils.text_column(st.session_state.df)]):
                        l_annots = st.session_state.annotations[idx]
                        for start, end in utils.find_spans(txt_val, sel_text, whole_word):
                            # Les anciennes annotations peuvent finir par une espace (« huile »)
                            if not any(a['label'] == sel_lbl and a['text'].strip() == sel_text
                                       and a['start'] <= start and end <= a['end'] for a in l_annots):
                                l_annots.append({'start': start, 'end': end, 'label': sel_lbl, 'text': sel_text})
                                count += 1
                     save_current_state()
                     st.toast(f"Ajouté : {count} occurrences")
                     st.rerun()
                 else:
                     st.error("Erreur sélection")

        st.markdown("### Texte")
        with st.container(border=True):
             annotated_text(*create_annotated_text_view(current_text, current_annotations))

        # Liste Annotations current (GRID 2 COLUMNS)
        if current_annotations:
            st.markdown("#### Annotations actives")
            
            cols_grid = st.columns(2)
            for i, annot in enumerate(current_annotations):
                 with cols_grid[i % 2].container(border=True):
                     c_pill, c_del = st.columns([8, 1])
                     with c_pill:
                         # Utilisation de annotated_text pour le style pillule
                         color = st.session_state.labels.get(annot['label'], "#CCCCCC")
                         annotated_text((annot['text'], annot['label'], color, couleur_texte(color)))
                     
                     with c_del:
                         if st.button("❌", key=f"del_{i}", help="Supprimer", type="tertiary"):
                             st.session_state.annotations[st.session_state.current_index].pop(i)
                             save_current_state()
                             st.rerun()

if __name__ == "__main__":
    main()
