import json
import re
from collections import Counter

import streamlit as st

from pages_streamlit.lootbox_calcul import AM_PAR_LOOTBOX, budget, catalogue, cout_objectif, cumul
from pages_streamlit.orion import BUILDINGS


def fmt(valeur):
    return f"{valeur:,}".replace(",", " ")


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
    actuel = debut.number_input("Niveau actuel", 0, 149, value=None, placeholder="Cible − 1",
                                key=f"{cle}_actuel", persist_state="session",
                                help="Laisse vide pour acheter uniquement le niveau visé.")
    cible = fin.number_input("Niveau visé", 1, 150, value=None, placeholder="Ex. 47",
                             key=f"{cle}_cible", persist_state="session")
    quantite = nombre.number_input("Quantité", min_value=1, key=f"{cle}_quantite", persist_state="session")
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
    st.caption(f"**{quantite} × niv. {niveaux}** · {fmt(cout.metal)} métal · "
               f"{fmt(cout.cristal)} cristal · {fmt(cout.deuterium)} deutérium")
    if nom == "Technologie Graviton":
        st.info("Graviton demande uniquement de l’énergie. Aucune lootbox n’est nécessaire.")
    return cout


def lootbox(data):
    groupes = catalogue(data, BUILDINGS)
    lignes = st.session_state.setdefault("loot_objectifs", [0])
    titre, importer = st.columns([2, 1], vertical_alignment="center")
    titre.title("Lootbox")
    with importer.popover("Importer OGLight", width="stretch"):
        import_oglight(groupes)

    st.write(f"Une lootbox de métal coûte **{fmt(AM_PAR_LOOTBOX)} AM**. "
             "Indique son contenu et les taux proposés par ton marchand.")
    contenu, cristal, deut = st.columns([1.5, 1, 1], vertical_alignment="bottom")
    saisie = contenu.text_input("Métal par lootbox", placeholder="Ex. 1 000 000 000", key="loot_metal",
                                max_chars=40, persist_state="session").strip()
    # Taux moyens du marchand pour une vente de métal (base 3).
    # https://board.fr.ogame.gameforge.com/index.php?thread/710840-les-options-payantes/
    taux_c = cristal.number_input("Cristal pour 3 métal", 0.01, 2.0, 1.79, 0.01,
                                  key="loot_cristal", persist_state="session")
    taux_d = deut.number_input("Deutérium pour 3 métal", 0.01, 1.0, 0.89, 0.01,
                               key="loot_deut", persist_state="session")
    resume = st.container()
    st.subheader("Objectifs")
    st.caption("Pour 16 fois le niveau 47, laisse le niveau actuel vide, vise 47 et saisis 16 en quantité. "
               "De 47 à 50, tu paies les niveaux 48, 49 et 50.")
    couts = []
    for numero in lignes:
        with st.container(border=True):
            couts.append(saisir_objectif(groupes, numero))
    st.button("Ajouter un objectif", icon=":material/add:", on_click=ajouter_objectifs, key="loot_ajouter")

    afficher_resultats(resume, couts, saisie, taux_c, taux_d)
    st.caption("Le classeur de l’application n’intègre pas la mise à jour Orion. "
               "Les coûts des bâtiments Orion proviennent du simulateur Orion.")
    st.warning("Ces estimations sont fournies à titre indicatif. Avant tout achat, nous te conseillons "
               "de vérifier toi-même les coûts, le contenu des lootboxes et les taux du marchand en jeu.")


def afficher_resultats(resume, couts, saisie, taux_c, taux_d):
    if not saisie:
        resume.info("Indique la quantité de métal reçue par lootbox pour obtenir le nombre de boîtes et le coût en AM.")
        return
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:[.\s][0-9]{3})+", saisie):
        resume.error("Saisis une quantité entière de métal, par exemple 1 000 000 000.")
        return
    metal = int(re.sub(r"[.\s]", "", saisie))
    if not metal:
        resume.error("La quantité de métal par lootbox doit être positive.")
        return
    if None in couts:
        resume.info("Complète le niveau visé de chaque objectif pour calculer le total.")
        return

    total = cumul(couts)
    plan = budget(total, metal, taux_c, taux_d)
    with resume.container(horizontal=True, horizontal_alignment="distribute", border=True):
        st.metric("Lootboxes de métal", fmt(plan.nombre), width="content")
        st.metric("Coût des lootboxes", f"{fmt(plan.antimatiere)} AM", width="content")
        st.metric("Métal nécessaire", fmt(plan.metal), width="content")
    resume.caption(f"{fmt(plan.nombre * metal)} métal dans les boîtes · "
                   f"**{fmt(plan.reste)} métal restant** après les échanges et les dépenses.")

    st.subheader("Répartition du métal")
    st.dataframe({
        "Utilisation": ["À conserver", "Échange contre du cristal", "Échange contre du deutérium"],
        "Métal à prévoir": [fmt(plan.a_garder), fmt(plan.pour_cristal), fmt(plan.pour_deuterium)],
        "Ressources pour les objectifs": [
            f"{fmt(total.metal)} métal", f"{fmt(total.cristal)} cristal", f"{fmt(total.deuterium)} deutérium",
        ],
    }, hide_index=True, width="stretch")
    st.caption("Les objectifs sont additionnés avant les échanges. Le nombre de boîtes est arrondi au supérieur. "
               "Le total en AM exclut les appels au marchand. Stocks, capacité des hangars et énergie sont hors calcul.")
