from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pages_streamlit.orion import (
    BUILDINGS, RESOURCES, bilan_mission, cadence_orion, cadence_soutenable, classe_orion,
    compte_orion, couts_orion, fmt, niveau_scan,
)
from pages_streamlit.orion_projection import charger_releves, preparer_projection, projeter_profil


def tableau_scenarios(niveau, general, renforcement, modules, weights, scans_par_mission,
                      prix_lithium, frais_flotte, cadence, production, capital, jours):
    missions, scans = charger_releves()
    rows = []
    for mode, libelle_mode in (("pve", "JcE"), ("pvp", "JcJ")):
        for kind, libelle_type in (("combat", "Combat"), ("delivery", "Livraison")):
            preparation = preparer_projection(missions, scans, niveau, mode, kind, general,
                                              renforcement, modules, weights)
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
                        "Rapports": projection["n"], "Collectes connues": projection["n_collecte"],
                        "Niveaux observés": f"{projection['min']}–{projection['max']}",
                        "Gain extrapolé": projection["extrapole"],
                        "Lithium extrapolé": projection["scan_extrapole"] or projection["collecte_extrapolee"],
                    })
    return pd.DataFrame(rows)


def carte_gains(groupe, borne):
    gains = groupe.pivot(index="Étoiles", columns="Vagues", values="Gain net")
    survol = [
        [f"{fmt(row['Gain net'])} éq. métal nets<br>{fmt(row['Gain brut'])} bruts"
         f"<br>{fmt(row['Lithium'])} lithium" for _, row in vague.iterrows()]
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
    with st.expander("Compte et investissement"):
        planets, minimum, capital, weights = compte_orion(univers, regles)
    niveau_compte = int(planets["Scanner"].sum())
    if not niveau_compte:
        st.info("Ouvre « Compte et investissement » pour renseigner tes scanners ou importer ton compte OGLight.")
        return
    with st.expander(f"Hypothèses communes · {univers.nom}"):
        niveau = niveau_scan(prefix, niveau_compte, st)
        general, renforcement = classe_orion(prefix)
        scans, ratio, unit, fuel, losses, _ = couts_orion(prefix, regles, planets, weights)
        cadence, jours, production, _ = cadence_orion(prefix, planets, minimum)
    modules = {code: int(planets[name].sum()) for code, (name, _) in BUILDINGS.items()}
    table = tableau_scenarios(niveau, general, renforcement, modules, weights, scans,
                              ratio * unit, fuel * weights[2] + losses, cadence, production, capital, jours)
    st.subheader("Gain net par mission")
    st.caption(f"{univers} · Scan niveau {niveau} · Investissement {'minimal ' if minimum else ''}de "
               f"{fmt(capital)} éq. métal. Vert pour un gain, rouille pour une perte, blanc autour de zéro. "
               "Les quatre cartes utilisent la même échelle. Survole une case pour lire les montants.")
    borne = max(1, table["Gain net"].abs().max())
    for i, (mission, groupe) in enumerate(table.groupby("Mission", sort=False)):
        if i % 2 == 0:
            columns = st.columns(2)
        with columns[i % 2]:
            st.markdown(f"**{mission}**")
            st.plotly_chart(carte_gains(groupe, borne), width="stretch", config={"displayModeBar": False})
            repere = groupe.iloc[0]
            st.caption(f"{repere['Rapports']} rapport(s) de gains · niveaux {repere['Niveaux observés']} · "
                       f"{repere['Collectes connues']} collecte(s) au coût connu."
                       + (" Gain extrapolé." if repere["Gain extrapolé"] else "")
                       + (" Coût du lithium extrapolé." if repere["Lithium extrapolé"] else ""))

    st.subheader("À difficulté égale")
    st.caption(f"Trois étoiles, trois vagues. Les gains sont en équivalent métal. Le solde à {jours} jours "
               "déduit l’investissement du compte. Un délai vide indique que la cadence ou le gain net ne permet pas de l’amortir.")
    reference = table[(table["Étoiles"] == 3) & (table["Vagues"] == 3)]
    colonnes = ["Mission", "Gain brut", "Lithium", "Gain net", "Net/j", "Solde à terme", "Amortissement (j)"]
    st.dataframe(reference[colonnes].round(), hide_index=True, width="stretch")
    with st.expander("Détail des 200 scénarios"):
        st.caption("Une ligne par combinaison. Clique sur un en-tête pour trier les résultats. "
                   "Les colonnes Métal, Cristal, Deutérium et Lithium sont exprimées en unités de la ressource.")
        affichage = table.round({col: 0 for col in [*RESOURCES, "Vaisseaux", *colonnes[1:-1]]})
        st.dataframe(affichage, hide_index=True, width="stretch",
                     column_config={"Missions/j": st.column_config.NumberColumn(format="%.2f")})
    st.caption("Ces projections supposent une collecte réussie. Les 200 combinaisons sont simulées "
               "à partir des mêmes 71 rapports. Leur fréquence d’apparition en jeu reste inconnue. "
               "[Observations OStatsSync](https://sync.ostats.eu/en/orion-research)")
