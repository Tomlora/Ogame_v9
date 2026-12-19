from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pages_streamlit.orion import (
    RESOURCES, bilan_mission, cadence_soutenable, compte_orion, fmt,
    historique_personnel, methode_orion, niveaux_mission, reglages_orion,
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
    planets, capital, compte, unite = compte_orion(univers, regles)
    niveau_compte = sum(compte.scanners)
    if not niveau_compte:
        st.info("Renseigne ton scanner ou importe ton compte OGLight.")
        historique_personnel(univers)
        return
    niveau_scan, niveau = niveaux_mission(prefix, niveau_compte)
    couts, rythme, parts = reglages_orion(prefix, regles, planets, compte, unite)
    scans, ratio, unit, fuel, losses, _ = couts
    cadence, jours, production = rythme
    table = tableau_scenarios(compte, niveau_scan, niveau, parts, scans,
                              ratio * unit, fuel * compte.poids[2] + losses, cadence, production, capital, jours)
    st.subheader("3 étoiles · 3 vagues",
                 help="Moyenne à poids égaux entre les variantes. Le solde déduit le coût des bâtiments.")
    reference = table[(table["Étoiles"] == 3) & (table["Vagues"] == 3)]
    colonnes = ["Mission", "Gain brut", "Meilleur brut", "Gain net", "Net/j", "Amortissement (j)", "Solde à terme"]
    st.dataframe(reference[colonnes].round().rename(columns={
        "Gain brut": "Brut moyen", "Gain net": "Net moyen", "Solde à terme": f"Solde à {jours} j",
    }), hide_index=True, width="stretch")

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

    historique_personnel(univers)
    methode_orion()
