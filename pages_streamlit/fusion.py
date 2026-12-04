from pathlib import Path

import pandas as pd
import streamlit as st


def repartition_fusion():
    releve = Path(__file__).with_name("fusion_2026-12-04.csv")
    effectifs = pd.read_csv(releve, index_col="Origine")
    destinations = effectifs.sum()
    origines_connues = effectifs.drop(index="Origine indéterminée")
    comptes_retrouves = origines_connues.sum(axis=1)

    st.header("Fusion 2026")
    st.caption(
        "Relevé du 4 décembre 2026 · Comptes actifs et en mode vacances réunis, "
        "y compris les inactifs en vacances. Les comptes bannis et administrateurs sont exclus."
    )
    provenance, destination = st.tabs(["Provenance des joueurs", "Destination des joueurs"])

    def pourcentage(valeur):
        return f"{valeur:.1%}".replace(".", ",").replace("%", " %")

    with provenance:
        st.subheader("D’où viennent les joueurs de chaque nouvel univers ?")
        st.write(
            "Chaque colonne représente 100 % des comptes du nouvel univers. "
            "Son effectif figure entre parenthèses. Les origines indéterminées sont incluses."
        )
        parts = effectifs.div(destinations, axis="columns")
        parts.columns = [f"{nom} ({total:,})".replace(",", " ") for nom, total in destinations.items()]
        tableau = parts.style.format(pourcentage).highlight_max(
            axis=0, subset=pd.IndexSlice[origines_connues.index, :], props="font-weight: bold;"
        )
        st.table(tableau)

    with destination:
        st.subheader("Où sont allés les joueurs de chaque ancien univers ?")
        st.write(
            "Chaque ligne représente 100 % des comptes retrouvés pour cet ancien univers. "
            "La destination la plus fréquente apparaît en gras."
        )
        parts = origines_connues.div(comptes_retrouves, axis="index")
        parts.insert(0, "Comptes retrouvés", comptes_retrouves)
        tableau = parts.style.format(pourcentage, subset=destinations.index).highlight_max(
            axis=1, subset=destinations.index.tolist(), props="font-weight: bold;"
        )
        st.table(tableau)

    st.caption(
        "Les provenances sont estimées à partir des cartes des 15 anciens univers du "
        "26 novembre et des pseudos relevés le 30 novembre."
    )
