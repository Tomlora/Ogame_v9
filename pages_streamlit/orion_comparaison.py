from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pages_streamlit.orion import (
    RESOURCES, bilan_mission, cadence_soutenable, choix_mission, compte_orion, fmt,
    historique_personnel, methode_orion, niveaux_mission, reglages_orion, resultats_mission,
)
from pages_streamlit.orion_projection import modeles_disponibles, preparer_projection, projeter_profil


MODES = (("pve", "JcE"), ("pvp", "JcJ"))
TYPES = (("combat", "Combat"), ("delivery", "Livraison"))


def bilan_scenario(projection, couts, rythme, capital):
    scans, prix_lithium, frais_flotte = couts
    cadence, jours, production = rythme
    lithium, net = bilan_mission(projection, scans, prix_lithium, frais_flotte)
    missions = cadence_soutenable(cadence, production, lithium)
    quotidien = net * missions
    return {
        **dict(zip(RESOURCES, projection["ressources"])),
        "Vaisseaux": projection["vaisseaux"], "Gain brut": projection["brut"],
        "Lithium": lithium, "Gain net": net, "Missions/j": missions,
        "Net/j": quotidien, "Solde à terme": jours * quotidien - capital,
        "Amortissement (j)": ceil(capital / quotidien) if quotidien > 0 else None,
        "Meilleur brut": projection["meilleur"], "Meilleure variante": projection["variante"],
        **{f"Plafond {nom}": limite for nom, limite in zip(RESOURCES, projection["limites"])},
    }


def tableau_scenarios(compte, niveau_scan, niveau, parts, couts, rythme, capital):
    rows = []
    for mode, libelle_mode in MODES:
        for kind, libelle_type in TYPES:
            modeles = modeles_disponibles(kind, niveau)
            preparation = preparer_projection(compte, niveau_scan, niveau, mode, modeles, parts)
            for etoiles in range(1, 6):
                for vagues in range(1, 11):
                    projection = projeter_profil(preparation, vagues, etoiles)
                    rows.append({
                        "Mission": f"{libelle_mode} · {libelle_type}", "Étoiles": etoiles, "Vagues": vagues,
                        "Variantes": len(modeles), **bilan_scenario(projection, couts, rythme, capital),
                    })
    return pd.DataFrame(rows)


def tableau_variantes(compte, scan, niveau, mission, parts, couts, rythme, capital):
    lignes = []
    for modele in modeles_disponibles(None, niveau):
        ligne = {"Variante": modele.nom}
        for mode, nom in MODES:
            preparation = preparer_projection(compte, scan, niveau, mode, [modele], parts)
            projection = projeter_profil(preparation, mission.vagues, mission.etoiles)
            bilan = bilan_scenario(projection, couts, rythme, capital)
            ligne[f"Brut {nom}"] = bilan["Gain brut"]
            ligne[f"Net {nom}"] = bilan["Gain net"]
            ligne[f"Net/j {nom}"] = bilan["Net/j"]
        lignes.append(ligne)
    return pd.DataFrame(lignes).round()


def synthese(table, mission, jours, selection):
    reference = table[(table["Étoiles"] == mission.etoiles) & (table["Vagues"] == mission.vagues)]
    lignes = {
        "Gain net": "Gain net", "Gain brut": "Gain brut", "Lithium": "Lithium nécessaire",
        **{nom: nom for nom in RESOURCES}, "Vaisseaux": "Vaisseaux récupérés",
        "Meilleur brut": "Meilleur brut", "Meilleure variante": "Meilleure variante",
        **{f"Plafond {nom}": f"Plafond · {nom.lower()}" for nom in RESOURCES},
        "Missions/j": "Missions par jour", "Net/j": "Gain net par jour",
        "Solde à terme": f"Solde à {jours} j", "Amortissement (j)": "Amortissement",
    }

    def afficher(cle, valeur):
        if cle == "Meilleure variante":
            return valeur
        if cle == "Amortissement (j)":
            return "Non atteint" if pd.isna(valeur) else f"{fmt(valeur)} jours"
        return fmt(valeur, 2 if cle == "Missions/j" else 0)

    colonnes = {"Indicateur": list(lignes.values())}
    if mission.variante or mission.genre == "Tous":
        colonnes["Ma mission"] = [afficher(cle, selection[cle]) for cle in lignes]
    for _, ligne in reference.iterrows():
        nom = ligne["Mission"]
        if not mission.variante and nom == f"{mission.mode} · {mission.genre}":
            nom = f"✓ {nom}"
        colonnes[nom] = [afficher(cle, ligne[cle]) for cle in lignes]
    return pd.DataFrame(colonnes)


def carte_gains(groupe, borne, unite):
    gains = groupe.pivot(index="Étoiles", columns="Vagues", values="Gain net")
    survol = [
        [f"{fmt(row['Gain net'])} {unite} (net)<br>{fmt(row['Gain brut'])} bruts"
         f"<br>Meilleur brut · {fmt(row['Meilleur brut'])}<br>{fmt(row['Lithium'])} lithium" for _, row in vague.iterrows()]
        for _, vague in groupe.sort_values(["Étoiles", "Vagues"]).groupby("Étoiles")
    ]
    fig = go.Figure(go.Heatmap(
        x=gains.columns.tolist(), y=gains.index.tolist(), z=gains.to_numpy(),
        zmin=-borne, zmax=borne, colorscale=[[0, "#bd452e"], [0.5, "#ede9e0"], [1, "#007665"]],
        xgap=2, ygap=2, showscale=False, text=survol,
        hovertemplate="%{y} ★ · %{x} vague(s)<br>%{text}<extra></extra>",
    ))
    fig.update_layout(height=215, margin=dict(l=0, r=0, t=4, b=0),
                      xaxis=dict(title="Vagues", dtick=1, fixedrange=True),
                      yaxis=dict(tickvals=list(range(1, 6)), ticksuffix=" ★", fixedrange=True))
    return fig


def comparaison_orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    st.title("Comparatif Orion")
    planets, capital, compte, unite = compte_orion(univers, regles)
    niveau_compte = sum(compte.scanners)
    if not niveau_compte:
        st.info("Renseigne ton scanner ou importe ton compte OGLight.")
        historique_personnel(univers)
        return
    niveau_scan, niveau = niveaux_mission(prefix, niveau_compte)
    reglages = reglages_orion(prefix, regles, planets, compte, unite)
    frais, rythme, parts = reglages
    scans, ratio, unit, fuel, losses, _ = frais
    couts = scans, ratio * unit, fuel * compte.poids[2] + losses
    table = tableau_scenarios(compte, niveau_scan, niveau, parts, couts, rythme, capital)

    ensemble, variantes, detail = st.tabs(["Vue d’ensemble", "Par variante", "Ma mission"])
    with detail:
        mission = choix_mission(prefix, niveau)
        simulation = resultats_mission(prefix, planets, capital, compte, unite, niveau_scan, niveau, mission, reglages)
    with variantes:
        st.subheader(f"{mission.difficulte} · {unite}")
        par_variante = tableau_variantes(compte, niveau_scan, niveau, mission, parts, couts, rythme, capital)
        affichage = par_variante.style.format(fmt, subset=par_variante.columns.drop("Variante"))
        st.dataframe(affichage, hide_index=True, width="stretch", height="content")
    with ensemble:
        st.subheader(f"{mission.difficulte} · {unite}",
                     help="Réglages repris de « Ma mission ». Les variantes ont le même poids. "
                          "Les plafonds par ressource ne se cumulent pas.")
        choix = mission.variante.nom if mission.variante else "Toutes les variantes"
        st.caption(f"Ma mission · {mission.mode} · {mission.genre} · {choix}   |   Comparaison avec les moyennes par catégorie")
        selection = bilan_scenario(simulation, couts, rythme, capital)
        st.dataframe(synthese(table, mission, rythme[1], selection),
                     hide_index=True, width="stretch", height="content")
        afficher_cartes(table, unite)

    historique_personnel(univers)
    methode_orion()


def afficher_cartes(table, unite):
    st.subheader(f"Gain net par mission · {unite}",
                 help="Même échelle sur les quatre cartes. Survole une case pour afficher les gains et le lithium nécessaire.")
    st.caption("Vert · gain    |    Blanc · équilibre    |    Rouge · perte")
    borne = max(1, table["Gain net"].abs().max())
    for i, (mission, groupe) in enumerate(table.groupby("Mission", sort=False)):
        if i % 2 == 0:
            columns = st.columns(2)
        with columns[i % 2]:
            st.markdown(f"**{mission}**")
            st.plotly_chart(carte_gains(groupe, borne, unite), width="stretch", config={"displayModeBar": False})

    with st.expander("Détail des 200 scénarios"):
        st.caption("Les plafonds par ressource ne se cumulent pas.")
        affichage = table.round({col: 0 for col in table.select_dtypes("number") if col != "Missions/j"})
        st.dataframe(affichage, hide_index=True, width="stretch",
                     column_config={"Missions/j": st.column_config.NumberColumn(format="%.2f")})
