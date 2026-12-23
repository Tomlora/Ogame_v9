import json
import re
from collections import Counter

import streamlit as st

from pages_streamlit.lootbox_calcul import AM_PAR_LOOTBOX, Ressources, budget, catalogue, cout_objectif, cumul
from pages_streamlit.orion import BUILDINGS


STYLE_LOOTBOX = """
<style>
.st-key-loot_metal input, .st-key-loot_stocks input {
    font-variant-numeric: tabular-nums;
    font-size: 1rem;
    word-spacing: .12em;
}
.st-key-loot_resultat {
    background: linear-gradient(110deg, #083653, #0b253f);
    border: 1px solid #19799e;
    border-radius: 12px;
    padding: 1rem 1.4rem;
}
.st-key-loot_resultat [data-testid="stMetricValue"] {
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    white-space: normal;
    overflow-wrap: anywhere;
}
.st-key-loot_resultat [data-testid="stColumn"]:first-child [data-testid="stMetricValue"] {
    color: #63defb;
}
.st-key-loot_ressources [data-testid="stMetricValue"] {
    font-size: 1.25rem;
    font-variant-numeric: tabular-nums;
}
</style>
"""


# Les champs Streamlit restent responsables de la validation et de l'état de session.
# Seul l'affichage des milliers doit réagir à chaque frappe, côté navigateur.
JS_MILLIERS = r"""
export default function() {
    const champs = document.querySelectorAll(".st-key-loot_metal input, .st-key-loot_stocks input");

    function effacer(event) {
        const champ = event.currentTarget;
        const i = champ.selectionStart;
        if (i !== champ.selectionEnd) return;
        // En bord de groupe, effacer le chiffre voisin avec le séparateur.
        if (event.inputType === "deleteContentBackward" && champ.value[i - 1] === "\u00a0")
            champ.setSelectionRange(i - 2, i);
        if (event.inputType === "deleteContentForward" && champ.value[i] === "\u00a0")
            champ.setSelectionRange(i, i + 2);
    }

    function formater(event) {
        const champ = event.currentTarget;
        const texte = champ.value;
        if (event.isComposing) return;
        if (!/^[0-9\u00a0]*$/.test(texte) && !/^\d{1,3}(?:[.\s]\d{3})+$/.test(texte.trim())) return;
        const chiffres = texte.replace(/[.\s]/g, "");
        const groupe = chiffres.replace(/\B(?=(\d{3})+$)/g, "\u00a0");
        if (groupe === texte) return;
        const droite = texte.slice(champ.selectionStart).replace(/\D/g, "").length;
        const position = Math.max(0, groupe.length - droite - Math.floor(droite / 3));
        champ.setRangeText(groupe, 0, texte.length);
        champ.setSelectionRange(position, position);
    }

    champs.forEach(champ => {
        champ.inputMode = "numeric";
        champ.addEventListener("beforeinput", effacer);
        champ.addEventListener("input", formater);
    });
    return () => champs.forEach(champ => {
        champ.removeEventListener("beforeinput", effacer);
        champ.removeEventListener("input", formater);
    });
}
"""


def fmt(valeur):
    return f"{valeur:,}".replace(",", "\u00a0")


def lire_montant(texte, libelle):
    texte = texte.strip()
    if not texte:
        return 0
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:[.\s][0-9]{3})+", texte):
        raise ValueError(f"{libelle} doit être un nombre entier sans signe, par exemple 1 000 000.")
    return int(re.sub(r"[.\s]", "", texte))


NOMS_RESSOURCES = ("Métal", "Cristal", "Deutérium")


def vider_stocks():
    for ressource in Ressources._fields:
        st.session_state[f"loot_stock_{ressource}"] = ""


def saisir_stocks():
    with st.expander("Ressources disponibles", icon=":material/inventory_2:", key="loot_stocks"):
        st.caption("Indique les ressources que tu peux consacrer à l’ensemble de tes objectifs. "
                   "Laisse les champs vides pour partir de zéro.")
        valeurs = [
            colonne.text_input(nom, placeholder="0", key=f"loot_stock_{ressource}",
                               max_chars=40, persist_state="session")
            for colonne, nom, ressource in zip(st.columns(3), NOMS_RESSOURCES, Ressources._fields)
        ]
        st.button("Remettre les stocks à zéro", key="loot_vider_stocks", on_click=vider_stocks,
                  icon=":material/restart_alt:", type="tertiary")
    try:
        return Ressources(*(lire_montant(valeur, f"Le stock de {nom.lower()}")
                            for valeur, nom in zip(valeurs, NOMS_RESSOURCES)))
    except ValueError as erreur:
        st.error(str(erreur))
        return None


def niveaux_oglight(export, code, recherche):
    astres = export.get("myPlanets") if isinstance(export, dict) else None
    if not isinstance(astres, dict):
        raise ValueError("Le fichier doit contenir la rubrique myPlanets d’un export OGLight.")
    type_astre = "moon" if code in ("41", "42", "43") else "planet"
    niveaux = Counter()
    manquants = 0
    for astre in astres.values():
        if not isinstance(astre, dict) or astre.get("type") not in ("planet", "moon"):
            continue
        if not recherche and astre["type"] != type_astre:
            continue
        niveau = astre.get(code)
        if type(niveau) is int and 0 <= niveau <= 150:
            niveaux[niveau] += 1
        else:
            manquants += 1
    if not niveaux:
        raise ValueError("Aucun niveau exploitable pour cet objectif dans le fichier.")
    if recherche:
        # La recherche est commune à tout le compte, même si certains astres sont en retard.
        return {max(niveaux): 1}, 0
    return niveaux, manquants


def supprimer_objectif(numero):
    st.session_state.loot_objectifs.remove(numero)
    for cle in list(st.session_state):
        if cle.startswith(f"loot_{numero}_"):
            del st.session_state[cle]


def ajouter_objectifs(groupe=None, nom=None, departs=None, cible=None):
    lignes = st.session_state.loot_objectifs
    numero = max(lignes, default=-1) + 1
    if departs is None:
        lignes.append(numero)
        return
    if len(lignes) == 1 and st.session_state.get(f"loot_{lignes[0]}_cible") is None:
        supprimer_objectif(lignes[0])
    for niveau, quantite in sorted(departs.items()):
        lignes.append(numero)
        cle = f"loot_{numero}"
        st.session_state[f"{cle}_groupe"] = groupe
        st.session_state[f"{cle}_nom_{groupe}"] = nom
        st.session_state[f"{cle}_actuel"] = niveau
        st.session_state[f"{cle}_cible"] = cible
        st.session_state[f"{cle}_quantite"] = quantite
        numero += 1


def import_oglight(groupes):
    st.caption("Importe les niveaux des bâtiments et recherches classiques. Les niveaux identiques "
               "sont regroupés et les recherches comptées une seule fois. La saisie FdV reste manuelle.")
    fichier = st.file_uploader("Export OGLight", type="json", key="loot_fichier")
    if fichier is None:
        return
    groupe = st.radio("Catégorie", ["Bâtiment", "Recherche"], horizontal=True, key="loot_import_groupe")
    nom = st.selectbox("Objectif", list(groupes[groupe]), key=f"loot_import_{groupe}")
    try:
        departs, manquants = niveaux_oglight(json.loads(fichier.getvalue()), groupes[groupe][nom].code,
                                            groupe == "Recherche")
    except (ValueError, RecursionError) as erreur:
        st.error(f"Import impossible. {erreur}")
        return
    if manquants:
        st.warning(f"{manquants} astre(s) sans niveau valide sont exclus du calcul.")
    st.write(" · ".join(f"{n} × niv. {niv}" for niv, n in sorted(departs.items())))
    cible = st.number_input("Niveau visé", 1, 150, value=None, key="loot_import_cible")
    if cible is not None:
        a_monter = {niv: n for niv, n in departs.items() if niv < cible}
        if not a_monter:
            st.info("Le niveau visé est déjà atteint partout.")
            return
        st.button("Ajouter aux objectifs", on_click=ajouter_objectifs, key="loot_import_ajouter",
                  args=(groupe, nom, a_monter, cible))


def saisir_objectif(groupes, numero):
    cle = f"loot_{numero}"
    lignes = st.session_state.loot_objectifs
    colonnes = st.columns([2, 4, 0.6] if len(lignes) > 1 else [2, 4], vertical_alignment="bottom")
    categorie, choix = colonnes[:2]
    groupe = categorie.selectbox("Catégorie", list(groupes), key=f"{cle}_groupe", persist_state="session")
    options = groupes[groupe]
    if groupe.endswith("FdV"):
        race_col, choix = choix.columns([1, 2])
        race = race_col.selectbox("Forme de vie", ["Humain", "Rocas", "Méca", "Kaelesh"],
                                  key=f"{cle}_race", persist_state="session")
        options = {nom: tech for nom, tech in options.items() if tech.forme_de_vie == race}
    nom = choix.selectbox("Objectif", list(options), key=f"{cle}_nom_{groupe}", persist_state="session")
    if len(lignes) > 1:
        colonnes[2].button("✕", help="Supprimer cet objectif", key=f"{cle}_supprimer",
                           on_click=supprimer_objectif, args=(numero,))

    debut, fin, nombre, remise = st.columns(4, vertical_alignment="bottom")
    actuel = debut.number_input("Niveau actuel", 0, 149, value=None, placeholder="Facultatif",
                                key=f"{cle}_actuel", persist_state="session",
                                help="Si tu passes du niveau 47 au niveau 50, le calcul inclut les niveaux 48, 49 et 50.")
    cible = fin.number_input("Niveau visé", 1, 150, value=None, placeholder="Ex. 47",
                             key=f"{cle}_cible", persist_state="session")
    quantite = nombre.number_input("Quantité", min_value=1, key=f"{cle}_quantite", persist_state="session",
                                   help="Pour la même amélioration sur 16 planètes, indique 16.")
    reduction = remise.number_input("Réduction (%)", 0.0, 100.0, step=0.25, key=f"{cle}_reduction",
                                    persist_state="session",
                                    help="Réduction de coût totale applicable à chaque niveau de cet objectif.")
    if cible is None:
        return None
    if actuel is None:
        actuel = cible - 1
    try:
        cout = cout_objectif(options[nom], actuel, cible, quantite, reduction)
    except ValueError as erreur:
        st.error(str(erreur))
        return None
    niveaux = str(cible) if actuel + 1 == cible else f"{actuel + 1} à {cible}"
    if nom == "Technologie Graviton":
        st.info("Graviton demande uniquement de l’énergie. Aucune lootbox n’est nécessaire.")
    return nom, niveaux, quantite, cout


def lootbox(data):
    st.html(STYLE_LOOTBOX)
    groupes = catalogue(data, BUILDINGS)
    lignes = st.session_state.setdefault("loot_objectifs", [0])
    titre, importer = st.columns([2, 1], vertical_alignment="center")
    titre.title("Lootbox")
    with importer.popover("Importer OGLight", width="stretch"):
        import_oglight(groupes)

    st.write(f"Une lootbox de métal coûte **{fmt(AM_PAR_LOOTBOX)} AM**. "
             "Ajuste les taux selon l’offre du marchand.")
    contenu, cristal, deut = st.columns([1.5, 1, 1], vertical_alignment="bottom")
    saisie = contenu.text_input("Métal par lootbox", placeholder="Ex. 1 000 000 000", key="loot_metal",
                                max_chars=40, persist_state="session").strip()
    # Taux moyens du marchand pour une vente de métal (base 3).
    # https://board.fr.ogame.gameforge.com/index.php?thread/710840-les-options-payantes/
    taux_c = cristal.number_input("Cristal pour 3 métal", 0.01, 2.0, 1.79, 0.01,
                                  key="loot_cristal", persist_state="session")
    taux_d = deut.number_input("Deutérium pour 3 métal", 0.01, 1.0, 0.89, 0.01,
                               key="loot_deut", persist_state="session")
    stocks = saisir_stocks()
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.subheader("Objectifs", width="content")
        st.button("Ajouter un objectif", icon=":material/add:", on_click=ajouter_objectifs, key="loot_ajouter")
    st.caption("Indique le niveau visé. Pour acheter plusieurs niveaux à la suite, précise aussi ton niveau actuel.")
    objectifs = []
    for numero in lignes:
        with st.container(border=True):
            objectifs.append(saisir_objectif(groupes, numero))

    if stocks is not None:
        afficher_resultats(objectifs, saisie, taux_c, taux_d, stocks)
    separer_milliers = st.components.v2.component("lootbox_milliers", js=JS_MILLIERS)
    separer_milliers(key="loot_separateurs")
    st.warning("Ces estimations sont fournies à titre indicatif. Avant tout achat, nous te conseillons "
               "de vérifier toi-même les coûts, le contenu des lootboxes et les taux du marchand en jeu.")


def afficher_resultats(objectifs, saisie, taux_c, taux_d, stocks):
    if not saisie:
        st.info("Indique le métal reçu par lootbox pour calculer le nombre de boîtes et le coût en AM.")
        return
    try:
        metal = lire_montant(saisie, "Le métal par lootbox")
    except ValueError as erreur:
        st.error(str(erreur))
        return
    if not metal:
        st.error("La quantité de métal par lootbox doit être positive.")
        return
    if None in objectifs:
        st.info("Complète le niveau visé de chaque objectif pour calculer le total.")
        return

    total = cumul(cout for _, _, _, cout in objectifs)
    plan = budget(total, metal, taux_c, taux_d, stocks)
    with st.container(key="loot_resultat"):
        boites, prix = st.columns([1, 1.25])
        boites.metric("Lootboxes de métal à acheter", fmt(plan.nombre))
        prix.metric("Coût total des lootboxes", f"{fmt(plan.antimatiere)} AM")
        precision = "Stocks déduits · " if any(stocks) else ""
        st.caption(f"{precision}{fmt(AM_PAR_LOOTBOX)} AM par lootbox · Hors appels au marchand")

    st.subheader("Ressources et échanges")
    with st.container(key="loot_ressources", horizontal=True, horizontal_alignment="distribute"):
        st.metric("Métal manquant" if any(stocks) else "Métal nécessaire", fmt(plan.metal_manquant), width="content")
        st.metric("Métal des lootboxes", fmt(plan.nombre * metal), width="content")
        st.metric("Métal restant", fmt(plan.reste), width="content")
    aligner = st.column_config.TextColumn(alignment="right")
    montants = {
        "Besoin total": [fmt(montant) for montant in total],
        "En stock": [fmt(montant) for montant in stocks],
        "À compléter": [fmt(montant) for montant in total.manquantes(stocks)],
        "Métal à échanger": ["—", fmt(plan.pour_cristal), fmt(plan.pour_deuterium)],
    }
    st.dataframe({"Ressource": list(NOMS_RESSOURCES), **montants},
                 column_config={nom: aligner for nom in montants}, hide_index=True)
    if any(stocks):
        st.caption("Ton métal sert d’abord aux objectifs, puis aux échanges. "
                   "Les surplus de cristal et de deutérium restent en stock.")
    with st.expander("Détail par objectif"):
        st.dataframe([
            {"Objectif": nom, "Niveaux à acheter": niveaux, "Quantité": quantite,
             "Métal": fmt(cout.metal), "Cristal": fmt(cout.cristal), "Deutérium": fmt(cout.deuterium)}
            for nom, niveaux, quantite, cout in objectifs
        ], column_config={nom: aligner for nom in ("Métal", "Cristal", "Deutérium")}, hide_index=True)
    st.caption("Le calcul déduit les stocks une seule fois du total des objectifs, puis arrondit le nombre "
               "de lootboxes au supérieur. La capacité des hangars et l’énergie sont hors calcul.")
