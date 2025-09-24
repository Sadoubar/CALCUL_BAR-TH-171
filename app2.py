import streamlit as st
import pandas as pd
import numpy as np

# Configuration de la page
st.set_page_config(
    page_title="Simulateur Prime Chauffage",
    page_icon="🔥",
    layout="wide"
)

# Injecter du CSS pour améliorer le style du tableau
st.markdown("""
<style>
    /* Style pour le tableau généré par pandas et affiché via st.markdown */
    .sim-table table {
        width: 100%;
        border-collapse: collapse;
        text-align: right;
    }
    .sim-table th, .sim-table td {
        padding: 8px 5px;
        border: 1px solid #e0e0e0;
        vertical-align: middle;
    }
    .sim-table thead th {
        text-align: center !important;
        background-color: #f8f9fa;
    }
    .sim-table tbody th {
        text-align: left;
        padding-left: 8px;
    }
</style>
""", unsafe_allow_html=True)

# --- Données Techniques (BAR-TH-171 et Ancien CDP) ---
DATA = {
    'maison': {
        'montants': {
            '111% ≤ ηs < 140%': {'chauffageSeul': 79500, 'chauffageEcs': 96700},
            '140% ≤ ηs < 170%': {'chauffageSeul': 91600, 'chauffageEcs': 111500},
            '170% ≤ ηs < 200%': {'chauffageSeul': 99700, 'chauffageEcs': 121400},
            'ηs ≥ 200%': {'chauffageSeul': 103400, 'chauffageEcs': 125800},
        },
        'surfaces': {
            '< 70 m²': 0.5, '70 à < 90 m²': 0.7, '90 à < 110 m²': 1.0,
            '110 à < 130 m²': 1.1, '≥ 130 m²': 1.6,
        }
    },
    'appartement': {
        'montants': {
            '111% ≤ ηs < 140%': {'chauffageSeul': 38400, 'chauffageEcs': 54000},
            '140% ≤ ηs < 170%': {'chauffageSeul': 44300, 'chauffageEcs': 62300},
            '170% ≤ ηs < 200%': {'chauffageSeul': 48200, 'chauffageEcs': 67800},
            'ηs ≥ 200%': {'chauffageSeul': 50000, 'chauffageEcs': 70300},
        },
        'surfaces': {
            '< 35 m²': 0.5, '35 à < 60 m²': 0.7, '60 à < 70 m²': 1.0,
            '70 à < 90 m²': 1.2, '90 à < 110 m²': 1.5, '110 à ≤ 130 m²': 1.9,
            '> 130 m²': 2.5,
        }
    },
    'zones': {'H1': 1.2, 'H2': 1.0, 'H3': 0.7},
    'efficacite_keys': ['111% ≤ ηs < 140%', '140% ≤ ηs < 170%', '170% ≤ ηs < 200%', 'ηs ≥ 200%'],
    'ancien_cdp': {
        'modeste_tres_modeste': 615400,
        'autre': 384600
    }
}


# --- Fonctions de l'Application ---

def check_password():
    """Retourne True si l'utilisateur a entré le bon mot de passe."""
    if "password_correct" not in st.session_state:
        st.session_state.password_correct = False

    if st.session_state.password_correct:
        return True

    st.title("Accès au Simulateur")
    st.write("Coup de Pouce Chauffage BAR-TH-171")
    password = st.text_input("Mot de passe", type="password", key="password_input")

    if st.button("Connexion"):
        if password == "GP78300":
            st.session_state.password_correct = True
            st.rerun()
        else:
            st.error("Mot de passe incorrect.")
    return False


def calculate_volume(montant_forfaitaire, surface_facteur, zone_facteur, multiplier=1):
    """Calcule le volume en kWhc."""
    if any(val is None for val in [montant_forfaitaire, surface_facteur, zone_facteur]):
        return 0.0
    return montant_forfaitaire * surface_facteur * zone_facteur * multiplier


def calculate_prime(volume_kwhc, prime_utilisateur_per_mwhc):
    """Calcule le montant final de la prime en euros."""
    if any(val is None for val in [volume_kwhc, prime_utilisateur_per_mwhc]):
        return 0.0
    return volume_kwhc / 1000 * prime_utilisateur_per_mwhc


def format_cell_html(val):
    """Formate un tuple (volume, prime, diff) en un bloc HTML pour une cellule de tableau."""
    volume_nouveau, prime_nouvelle, diff_euros = val

    vol_str = f"{volume_nouveau:,.0f}".replace(",", " ")
    prime_str = f"{prime_nouvelle:,.2f}".replace(",", " ")
    diff_str = f"{diff_euros:,.2f}".replace(",", " ")

    color = "red" if diff_euros < 0 else "#28a745"

    if diff_euros >= 0:
        diff_str = "+" + diff_str

    return f"""
        <div style="line-height: 1.4;">
            <div style="font-weight: bold; font-size: 1.1em;">{vol_str} kWhc</div>
            <div style="font-size: 1em;">{prime_str} €</div>
            <div style="font-size: 0.9em; color: {color};">({diff_str} €)</div>
        </div>
    """


def generate_gradient_style(column):
    """Génère le style de dégradé pour une colonne du tableau."""
    menage_type = column.name[1]
    num_rows = len(column)

    color_map = {
        'Très Mod.': {'hue': 210, 'saturation': 100, 'start_light': 95, 'end_light': 75},
        'Modeste': {'hue': 50, 'saturation': 100, 'start_light': 95, 'end_light': 75},
        'Autre': {'hue': 340, 'saturation': 100, 'start_light': 95, 'end_light': 80}
    }

    if menage_type not in color_map:
        return [''] * num_rows

    config = color_map[menage_type]
    styles = []
    for i in range(num_rows):
        progress = i / (num_rows - 1) if num_rows > 1 else 0
        lightness = config['start_light'] - (progress * (config['start_light'] - config['end_light']))
        styles.append(f"background-color: hsl({config['hue']}, {config['saturation']}%, {lightness}%)")

    return styles


def render_simulator_tab():
    """Affiche l'onglet principal du simulateur."""

    # --- Section Hypothèses et Paramétrage ---
    st.subheader("Hypothèses")
    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.markdown('**Bonification "Coup de Pouce" :** `x5` pour tous les ménages')
            st.markdown("""
                **Cibles de volume CEE (Ancien Dispositif) :**
                - Ménages Très Modestes & Modestes > **615 400 kWhc**
                - Autres Ménages > **384 600 kWhc**
            """)
    with col2:
        with st.container(border=True):
            st.markdown("**Valeur des Primes (€ / MWhc)**")
            p_col1, p_col2, p_col3 = st.columns(3)
            with p_col1:
                prime_tm = st.number_input("Très Modeste", value=7.5, step=0.1, format="%.2f")
            with p_col2:
                prime_m = st.number_input("Modeste", value=6.0, step=0.1, format="%.2f")
            with p_col3:
                prime_a = st.number_input("Autre", value=4.5, step=0.1, format="%.2f")

    # --- Section de Sélection ---
    st.subheader("Sélection du Projet")
    s_col1, s_col2, s_col3 = st.columns(3)
    with s_col1:
        logement = st.radio("Type de Logement", ["Maison", "Appartement"], horizontal=True)
        logement_key = 'maison' if logement == "Maison" else 'appartement'
    with s_col2:
        usage = st.radio("Usage de la PAC", ["Chauffage + ECS", "Chauffage Seul"], horizontal=True)
        usage_key = 'chauffageEcs' if usage == "Chauffage + ECS" else 'chauffageSeul'
    with s_col3:
        zone = st.radio("Zone Climatique", ["H1", "H2", "H3"], horizontal=True)

    # --- Tableau de Résultats ---
    st.subheader("Tableau de Résultats")

    surfaces_data = DATA[logement_key]['surfaces']
    montants_data = DATA[logement_key]['montants']
    zone_facteur = DATA['zones'][zone]
    primes_user = {'Très Mod.': prime_tm, 'Modeste': prime_m, 'Autre': prime_a}

    table_data = []
    for surface_label, surface_facteur in surfaces_data.items():
        row = {'Surface': surface_label}
        for efficacite_key in DATA['efficacite_keys']:
            for menage_type, prime_val in primes_user.items():
                # NOUVEAU calcul (correct)
                montant_forfaitaire_nouveau = montants_data[efficacite_key][usage_key]
                volume_nouveau = calculate_volume(montant_forfaitaire_nouveau, surface_facteur, zone_facteur,
                                                  multiplier=5)
                prime_nouvelle = calculate_prime(volume_nouveau, prime_val)

                # ANCIEN calcul (corrigé)
                if menage_type in ['Très Mod.', 'Modeste']:
                    volume_ancien = DATA['ancien_cdp']['modeste_tres_modeste']
                else:
                    volume_ancien = DATA['ancien_cdp']['autre']

                prime_ancienne = calculate_prime(volume_ancien, prime_val)
                diff_euros = prime_nouvelle - prime_ancienne

                row[(efficacite_key, menage_type)] = (volume_nouveau, prime_nouvelle, diff_euros)
        table_data.append(row)

    df = pd.DataFrame(table_data).set_index('Surface')
    df.columns = pd.MultiIndex.from_tuples(df.columns)

    styler = df.style.apply(generate_gradient_style, axis=0).format(format_cell_html)

    st.markdown(f"<div class='sim-table'>{styler.to_html()}</div>", unsafe_allow_html=True)


def render_info_tab():
    """Affiche le contenu de l'onglet Informations Pratiques."""
    st.header("Informations Pratiques")
    # Le contenu reste inchangé...
    col1, col2 = st.columns([2, 1])
    with col1:
        st.subheader("Comprendre l'Application de la PAC")
        st.markdown("""
        Le choix de l'application de la pompe à chaleur (PAC) dépend principalement des émetteurs de chaleur (radiateurs, plancher chauffant) présents dans le logement. Ce choix a un impact direct sur l'efficacité énergétique saisonnière (ηs) retenue et donc sur le montant de la prime.
        """)
        sub_col1, sub_col2 = st.columns(2)
        with sub_col1:
            st.info("""
            **Application Basse Température (BT)** Associée aux **planchers/murs/plafonds chauffants**. La PAC fonctionne à environ 35°C. C'est le mode le plus performant, qui permet d'atteindre une efficacité (ηs) plus élevée et donc une meilleure prime.
            """)
        with sub_col2:
            st.warning("""
            **Application Moyenne/Haute Température (MHT)** Associée aux **radiateurs classiques**, y compris les radiateurs "basse température". La PAC fonctionne à environ 55°C. C'est le cas le plus fréquent en rénovation.
            """)
        st.subheader("Comment Optimiser la Prime ?")
        st.markdown("""
        Plusieurs facteurs modulent le montant forfaitaire de base. Comprendre leur impact permet de maximiser la prime CEE.
        - **Usage "Chauffage + ECS" :** Couvrir également les besoins en Eau Chaude Sanitaire (ECS) augmente significativement la prime. Le gain est d'environ **+22% pour une maison** et peut atteindre **+40% pour un appartement** par rapport à un usage chauffage seul.
        - **Zone Climatique :** La France est divisée en 3 zones climatiques. La zone H1 (Nord, Est) est la plus favorisée.
            - Zone **H1** : Facteur x1.2 (**+20%** vs H2)
            - Zone **H2** : Facteur x1.0 (Référence)
            - Zone **H3** : Facteur x0.7 (**-30%** vs H2)
        - **Performance de la PAC (ηs) :** Une PAC plus performante (ηs élevé) donne droit à une prime plus importante. Le passage d'un palier d'efficacité à un autre peut donner une augmentation de 10 à 15%.
        """)
    with col2:
        with st.container(border=True):
            st.subheader("Points Clés du Dispositif")
            st.markdown("""
            - **Bonification x5 :** Coefficient multiplicateur unique de 5.
            - **Équipement remplacé :** Chaudière individuelle au charbon, fioul ou gaz.
            - **Logement :** Résidence principale de plus de 2 ans.
            - **Professionnel RGE :** Installation obligatoire par un professionnel qualifié.
            - **Non-cumul :** Avec BAR-TH-148 (si ECS) et BAR-TH-143.
            """)


# --- Programme Principal ---
if not check_password():
    st.stop()

logo_url = "https://media.cms.societes.espace-aubade.fr/uploads/media/h-740x505/06/1946-pompe-a-chaleur-eau-eau.jpg?v=1-0"
col1, col2 = st.columns([1, 5])
with col1:
    st.image(logo_url, width=250)
with col2:
    st.title('Simulateur "Coup de Pouce Chauffage"')
    st.caption("Basé sur la fiche CEE BAR-TH-171 (application au 01/10/2025)")

tab1, tab2 = st.tabs(["Simulateur", "Informations Pratiques"])

with tab1:
    render_simulator_tab()

with tab2:
    render_info_tab()

st.divider()
st.markdown(
    """
    <div style="text-align: center; font-size: 0.9em; color: #888;">
        Créé par <a href="https://www.linkedin.com/in/sadou-barry-881868164/" target="_blank">BARRY SADOU - GREEN ZONE</a> (passionné de data et IA)
    </div>
    """,
    unsafe_allow_html=True
)

