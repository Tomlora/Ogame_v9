from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pages_streamlit.orion import (
    RESOURCES, bilan_mission, cadence_orion, cadence_soutenable, classe_orion,
    compte_orion, couts_orion, creer_compte, fmt, historique_personnel, methode_orion, niveaux_mission, repartition_mixte,
)
from pages_streamlit.orion_projection import modeles_disponibles, preparer_projection, projeter_profil


def tableau_scenarios(compte, niveau_scan, niveau, parts, scans_par_mission,
                      prix_lithium, frais_flotte, cadence, production, capital, jours):
    rows = []
    for mode, libelle_mode in (("pve", "JcE"), ("pvp", "JcJ")):
        for kind, libelle_type in (("combat", "Combat"), ("delivery", "Livraison")):
            modeles = modeles_disponibles(kind, niveau)
            preparation = preparer_projection(compte, niveau_scan, niveau, mode, modeles, parts)
            for etoiles in range(1, 6):
                for vagues in range(1, 11):
                    projection = projeter_profil(preparation, vagues, etoiles)
                    lithium, net = bilan_mission(projection, scans_par_mission, prix_lithium, frais_flotte)
                    rythme = cadence_soutenable(cadence, production, lithium)
                    quotidien = net * rythme
                    rows.append({
                        "Mission": f"{libelle_mode} · {libelle_type}", "Étoiles": etoiles, "Vagues": vagues,
                        **dict(zip(RESOURCES, projection["ressources"])),
                        "Vaisseaux": projection["vaisseaux"], "Gain brut": projection["brut"],
                        "Lithium": lithium, "Gain net": net, "Missions/j": rythme,
                        "Net/j": quotidien, "Solde à terme": jours * quotidien - capital,
                        "Amortissement (j)": ceil(capital / quotidien) if quotidien > 0 else None,
                        "Meilleur brut": projection["meilleur"], "Meilleure variante": projection["variante"],
                        **{f"Plafond {nom}": limite for nom, limite in zip(RESOURCES, projection["limites"])},
                        "Variantes": len(modeles),
                    })
    return pd.DataFrame(rows)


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
    st.write("Compare les gains d’un même compte pour les missions JcE et JcJ, de 1 à 5 étoiles et de 1 à 10 vagues.")
    planets, minimum, capital, weights, unite = compte_orion(univers, regles)
    historique_personnel(univers)
    niveau_compte = int(planets["Scanner"].sum())
    if not niveau_compte:
        st.info("Renseigne ton niveau de scanner ou importe ton compte OGLight pour comparer les missions.")
        return
    with st.expander(f"Hypothèses communes · {univers.nom}"):
        niveau_scan, niveau = niveaux_mission(prefix, niveau_compte)
        general, renforcement = classe_orion(prefix)
        scans, ratio, unit, fuel, losses, _ = couts_orion(prefix, regles, planets, weights, unite)
        compte = creer_compte(planets, regles, weights, general, renforcement)
        cadence, jours, production = cadence_orion(prefix, planets, minimum, compte.production)
    parts = repartition_mixte(prefix)
    methode_orion(compte, minimum)
    table = tableau_scenarios(compte, niveau_scan, niveau, parts, scans,
                              ratio * unit, fuel * weights[2] + losses, cadence, production, capital, jours)
    st.subheader("À difficulté égale")
    st.caption(f"3 étoiles · 3 vagues. Gains en {unite}. Le solde à {jours} jours "
               "déduit l’investissement du compte. Un délai vide indique que la cadence ou le gain net ne permet pas de l’amortir.")
    st.caption("Le gain moyen donne le même poids à chaque variante simulée. La fréquence réelle des offres "
               "reste inconnue. Le meilleur brut correspond à la variante la plus rentable avec la répartition choisie.")
    reference = table[(table["Étoiles"] == 3) & (table["Vagues"] == 3)]
    colonnes = ["Mission", "Gain brut", "Meilleur brut", "Gain net", "Net/j", "Amortissement (j)", "Solde à terme", *RESOURCES, "Lithium"]
    st.dataframe(reference[colonnes].round().rename(columns={"Gain brut": "Brut moyen", "Gain net": "Net moyen"}), hide_index=True, width="stretch")

    st.subheader("Gain net par mission")
    st.caption(f"{univers} · Scan {niveau_scan} · Mission niveau {niveau} · Investissement {'minimal ' if minimum else ''}de "
               f"{fmt(capital)} {unite}. Vert pour un gain, rouille pour une perte, blanc autour de zéro. "
               "Les quatre cartes utilisent la même échelle. Survole une case pour lire les montants.")
    borne = max(1, table["Gain net"].abs().max())
    for i, (mission, groupe) in enumerate(table.groupby("Mission", sort=False)):
        if i % 2 == 0:
            columns = st.columns(2)
        with columns[i % 2]:
            st.markdown(f"**{mission}**")
            st.plotly_chart(carte_gains(groupe, borne, unite), width="stretch", config={"displayModeBar": False})
            repere = groupe.iloc[0]
            st.caption(f"{repere['Variantes']} variantes · Meilleur brut simulé · {repere['Meilleure variante']}")

    with st.expander("Détail des 200 scénarios"):
        st.caption("Une ligne par combinaison. Clique sur un en-tête pour trier les résultats. "
                   "Les colonnes Métal, Cristal, Deutérium et Lithium sont exprimées en unités de la ressource.")
        st.caption("Les plafonds par ressource attribuent tout le budget à une seule ressource à la fois. "
                   "Ils ne se cumulent pas et peuvent dépasser ce qu’une offre mixte permet réellement.")
        affichage = table.round({col: 0 for col in table.select_dtypes("number") if col != "Missions/j"})
        st.dataframe(affichage, hide_index=True, width="stretch",
                     column_config={"Missions/j": st.column_config.NumberColumn(format="%.2f")})
