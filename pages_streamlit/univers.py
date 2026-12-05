import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class Univers:
    nom: str
    numero: int
    communaute: str

    @property
    def identifiant(self):
        return f"{self.numero}{self.communaute}"

    @property
    def api(self):
        return f"https://s{self.numero}-{self.communaute}.ogame.gameforge.com/api"

    def __str__(self):
        return f"{self.nom} · {self.communaute.upper()} {self.numero}"


@st.cache_data(ttl=21600, show_spinner="Chargement des univers OGame…")
def catalogue_univers():
    with urllib.request.urlopen("https://lobby.ogame.gameforge.com/api/servers", timeout=15) as response:
        servers = json.load(response)
    univers = [Univers(s["name"], int(s["number"]), s["language"]) for s in servers
               if s.get("name") and re.fullmatch(r"[a-z]{2,3}", s.get("language", ""))]
    if not univers:
        raise ValueError("Le catalogue Gameforge est vide.")
    return sorted(univers, key=lambda u: (u.communaute != "fr", u.communaute, u.numero))


def univers_export_oglight(export, univers_courant):
    server_id = (export.get("serverData") or {}).get("serverFullID")
    if not server_id:
        return univers_courant
    for univers in catalogue_univers():
        if univers.identifiant == str(server_id).strip().lower():
            return univers
    raise ValueError(f"L’univers {server_id} est absent du catalogue.")


@st.cache_data(ttl=21600, show_spinner="Chargement des caractéristiques de l’univers…")
def parametres_univers(univers):
    with urllib.request.urlopen(f"{univers.api}/serverData.xml", timeout=15) as response:
        root = ET.parse(response).getroot()
    if root.tag != "serverData" or root.findtext("number") != str(univers.numero):
        raise ValueError("La fiche renvoyée ne correspond pas à l’univers sélectionné.")
    return {element.tag: element.text for element in root}
