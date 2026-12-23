import json
from dataclasses import dataclass, replace
from math import ceil
from typing import Optional

import pandas as pd
import streamlit as st

from pages_streamlit.univers import univers_export_oglight
from pages_streamlit.orion_projection import (
    Boosters, Compte, Modele, PALIERS_BOOSTER, modeles_disponibles, preparer_projection, projeter_profil,
)


# Identifiants et coûts du premier niveau en métal, cristal et deutérium.
BUILDINGS = {
    "45": ("Scanner", (90, 45, 15)),
    "4001": ("Centre de récupération", (75_000, 52_500, 22_500)),
    "4002": ("Laboratoire de lithium", (52_500, 37_500, 37_500)),
    "4003": ("Recyclage de métal", (112_500, 37_500, 18_000)),
    "4004": ("Traitement du cristal", (37_500, 67_500, 27_000)),
    "4005": ("Analyse des anomalies", (67_500, 37_500, 22_500)),
    "4006": ("Réservoirs de deutérium", (30_000, 37_500, 45_000)),
    "4007": ("Convertisseur catalytique", (127_500, 112_500, 52_500)),
}
RESOURCES = ("Métal", "Cristal", "Deutérium")


def oglight_levels(export):
    planets = export.get("myPlanets") if isinstance(export, dict) else None
    if not isinstance(planets, dict):
        raise ValueError("Le fichier doit contenir la rubrique myPlanets d’un export OGLight.")
    rows = []
    missing = 0
    for pid, planet in planets.items():
        if not isinstance(planet, dict) or planet.get("type") != "planet":
            continue
        row = {"Planète": str(planet.get("coords") or pid)}
        for tech, (name, _) in BUILDINGS.items():
            if tech not in planet:
                missing += 1
            level = planet.get(tech, 0)
            if type(level) is not int or not 0 <= level <= 150:
                raise ValueError(f"Niveau invalide pour {name} sur {row['Planète']}.")
            row[name] = level
        rows.append(row)
    if not rows or missing == len(rows) * len(BUILDINGS):
        raise ValueError("Cet export ne contient aucun niveau Orion sur les planètes.")
    return rows, missing


def level_cost(base, level):
    # Integer arithmetic preserves the game's per-resource floor on each level.
    return tuple(value * 3 ** (level - 1) // 2 ** (level - 1) for value in base)


def building_investment(planets):
    totals = {}
    for name, base in BUILDINGS.values():
        spent = [0, 0, 0]
        for level in planets[name].fillna(0):
            for step in range(1, int(level) + 1):
                for i, cost in enumerate(level_cost(base, step)):
                    spent[i] += cost
        totals[name] = spent
    return totals


def metal_value(resources, weights):
    return sum(quantity * weight for quantity, weight in zip(resources, weights))


def production_depuis_reference(niveaux, niveau_reference, production_reference):
    base = niveau_reference * 1.1 ** niveau_reference
    return sum(production_reference * niveau * 1.1 ** niveau / base for niveau in niveaux)


def fmt(value, decimals=0):
    if value == 0:
        value = 0
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def repartition_equilibree(totaux, nombre):
    rows = [{"Planète": f"Planète {i + 1}"} for i in range(nombre)]
    for name, total in totaux.items():
        niveau, reste = divmod(total, nombre)
        for i, row in enumerate(rows):
            row[name] = niveau + int(i < reste)
    return pd.DataFrame(rows)


def importer_compte():
    upload = st.session_state.orion_import
    st.session_state.pop("orion_import_erreur", None)
    if upload is None:
        st.session_state.pop("orion_import_actif", None)
        return
    try:
        export = json.loads(upload.getvalue())
        rows, missing = oglight_levels(export)
        if len(rows) > 18:
            raise ValueError("Le simulateur accepte de 1 à 18 planètes.")
        univers = univers_export_oglight(export, st.session_state.univers_selection)
        st.session_state.univers_selection = univers
        st.session_state.orion_import_actif = (univers.identifiant, upload.file_id, rows, missing)
    except (ValueError, RecursionError, AttributeError, OSError) as error:
        st.session_state.pop("orion_import_actif", None)
        st.session_state.orion_import_erreur = str(error)


def niveaux_compte(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    serveur, import_col = st.columns([3, 1], vertical_alignment="center")
    serveur.caption(f"{univers} · Économie ×{regles['speed']}", help=(
        f"Flottes pacifiques ×{regles['speedFleetPeaceful']} · Guerre ×{regles['speedFleetWar']} "
        f"· Stationnement ×{regles['speedFleetHolding']}"))
    with import_col.popover("Importer OGLight", width="stretch"):
        st.file_uploader("Importer un compte OGLight", type="json", key="orion_import",
                         on_change=importer_compte, help="L’import sélectionne l’univers du fichier.")
    if erreur := st.session_state.get("orion_import_erreur"):
        st.error(f"Import impossible. {erreur}")
    blank = {name: 0 for name, _ in BUILDINGS.values()}
    imported = st.session_state.get("orion_import_actif")
    source, rows, missing = "manuel", [], 0
    if imported and imported[0] == univers.identifiant:
        _, source, rows, missing = imported
        st.caption(f"Compte importé · {univers} · {len(rows)} planète(s)")
    key = f"{prefix}_{source}"
    if key not in st.session_state:
        st.session_state[key] = {
            "nombre": max(1, len(rows)), "manquants": missing,
            "planètes": rows + [dict(blank, Planète=f"Planète {i + 1}") for i in range(len(rows), 18)],
        }
    account = st.session_state[key]
    if account["manquants"]:
        st.warning(f"{account['manquants']} niveaux absents de l’export sont initialisés à zéro.")
    mode_col, nombre_col, saisie_col = st.columns([2, 1, 1])
    mode = mode_col.radio("Saisie des niveaux", ["Totaux du compte", "Par planète"], horizontal=True,
                          key=f"{key}_mode", help="Avec les totaux, les niveaux sont répartis au plus près de la moyenne.")
    count = nombre_col.number_input("Nombre de planètes", 1, 18, value=account["nombre"], key=f"{key}_nombre")
    account["nombre"] = count
    rows = account["planètes"][:count]
    aggregated = mode == "Totaux du compte"
    if aggregated:
        scanner_col = saisie_col
        if "totaux" not in account or (source != "manuel" and account.get("nombre_total") != count):
            account["nombre_total"] = count
            for name in blank:
                st.session_state.pop(f"{key}_totaux_{name}", None)
            account["totaux"] = {name: sum(row[name] for row in rows) for name in blank}
        target = account["totaux"]
        row_key = "totaux"
    else:
        index = saisie_col.selectbox("Planète à renseigner", range(count),
                                     format_func=lambda i: rows[i]["Planète"], key=f"{key}_planete")
        scanner_col = st
        if source != "manuel":
            account.pop("totaux", None)
        target = rows[index]
        row_key = str(index)

    def saisir(name, colonne):
        target[name] = colonne.number_input(
            name, min_value=0, max_value=2700 if aggregated else 150,
            value=target[name], key=f"{key}_{row_key}_{name}")

    saisir("Scanner", scanner_col)
    with st.expander("Autres bâtiments Orion"):
        columns = st.columns(4)
        for i, name in enumerate(nom for nom in blank if nom != "Scanner"):
            saisir(name, columns[i % 4])
    if aggregated:
        if max(target.values()) > 150 * count:
            st.error("Un total dépasse 150 niveaux par planète. Vérifie le total ou le nombre de planètes.")
            st.stop()
        # Garder notamment les scanners réels quand seul un module a été ajusté.
        resultat = pd.DataFrame(rows)
        modifies = {name: total for name, total in target.items() if total != resultat[name].sum()}
        if modifies:
            resultat[list(modifies)] = repartition_equilibree(modifies, count)[list(modifies)]
        return resultat, bool(modifies) and count > 1
    with st.expander("Tous les niveaux du compte"):
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    return pd.DataFrame(rows), False


def bonus_orion(prefix):
    ressources, flotte, lithium = st.columns(3, vertical_alignment="center")

    def pourcentage(valeur):
        return f"+{valeur} %" if valeur else "Sans bonus"

    res = ressources.selectbox("Ressources", PALIERS_BOOSTER, format_func=pourcentage,
                               key=f"{prefix}_bonus_ressources")
    vaisseaux = flotte.selectbox("Vaisseaux récupérés", PALIERS_BOOSTER, format_func=pourcentage,
                                 key=f"{prefix}_bonus_vaisseaux",
                                 help="S’applique aux vaisseaux des récompenses, hors recyclage.")
    double = lithium.toggle("Production de lithium ×2", key=f"{prefix}_double_lithium",
                            help="Deux fois plus de lithium pour le même coût de conversion.")
    return Boosters(double, res, vaisseaux)


def compte_orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    planets, minimum = niveaux_compte(univers, regles)
    general_col, unite_col, cout_col = st.columns(3, vertical_alignment="center")
    general = general_col.toggle("Classe Général", key=f"{prefix}_general")
    equivalent = unite_col.toggle("Afficher en équivalent métal", key=f"{prefix}_equivalent",
                                 help="Par défaut, on additionne les ressources et le coût de construction des vaisseaux.")
    renforcement = 0
    if general:
        renforcement = st.number_input("Renforcement du Général par les formes de vie (%)",
                                       min_value=0.0, key=f"{prefix}_renforcement")
    weights = (1, 1, 1)
    if equivalent:
        with st.expander("Taux d’échange"):
            c, d = st.columns(2)
            weights = (1, c.number_input("Valeur du cristal en métal", 0.01, value=1.5, key=f"{prefix}_cristal"),
                       d.number_input("Valeur du deutérium en métal", 0.01, value=3.0, key=f"{prefix}_deut"))
    unite = "éq. métal" if equivalent else "ressources"
    totals = building_investment(planets)
    capital = sum(metal_value(values, weights) for values in totals.values())
    with cout_col.popover("Coût des bâtiments"):
        detail = pd.DataFrame.from_dict(totals, orient="index", columns=RESOURCES)
        if equivalent:
            detail["Éq. métal"] = [metal_value(values, weights) for values in totals.values()]
        detail.loc["Total"] = detail.sum()
        st.dataframe(detail.apply(lambda column: column.map(fmt)))
        st.caption("Coûts de base, hors réductions et démolitions.")
    st.markdown("**Objets Orion**")
    boosters = bonus_orion(prefix)
    modules = {code: int(planets[name].sum()) for code, (name, _) in BUILDINGS.items()}
    compte = Compte(tuple(planets["Scanner"]), int(regles["speed"]), modules, weights, general, renforcement, boosters)
    if sum(compte.scanners):
        st.caption(f"Investissement {'minimal ' if minimum else ''}· {fmt(capital)} {unite}  •  "
                   f"Production à 100 % · {fmt(compte.production)} lithium/h")
    return planets, capital, compte, unite


def niveaux_mission(prefix, niveau_compte):
    c1, c2 = st.columns(2)
    scan = c1.number_input("Niveau du scan lancé", 1, niveau_compte, value=niveau_compte,
                           key=f"{prefix}_scan_cible_{niveau_compte}",
                           help="Ce niveau sert à estimer le coût du scan en lithium.")
    mission = c2.number_input("Niveau de la mission trouvée", min_value=1, value=scan,
                              key=f"{prefix}_anomalie_{scan}",
                              help="Niveau indiqué sur l’anomalie. Il sert à estimer les gains et le coût de collecte.")
    return scan, mission


def couts_orion(prefix, regles, planets, compte, unite):
    weights = compte.poids
    scan_count = st.number_input("Scans imputés par mission", min_value=0.0, value=1.0, step=0.25,
                                 key=f"{prefix}_nombre_scans",
                                 help="Compte les relances. Exemple · 0,5 si tu joues deux missions par scan.")
    c1, c2 = st.columns(2)
    with c1:
        fuel_factor = regles.get("globalDeuteriumSaveFactor")
        base_fuel = fuel_factor is not None and st.checkbox(
            f"Appliquer la consommation de l’univers (×{fuel_factor})", key=f"{prefix}_appliquer_conso",
            help="À cocher pour un coût de vol calculé à ×1, avec les bonus de ton compte déjà inclus.")
        fuel = st.number_input("Deutérium du vol à ×1" if base_fuel else "Deutérium de vol affiché en jeu",
                               min_value=0, key=f"{prefix}_vol_{bool(base_fuel)}")
        if base_fuel:
            fuel *= float(fuel_factor)
    with c2:
        estimate_debris = regles.get("debrisFactor") is not None and st.checkbox(
            "Estimer le recyclage de mes vaisseaux détruits", key=f"{prefix}_calcul_cdr",
            help="Utilise cette option pour des pertes qui génèrent un champ de débris au taux normal du serveur.")
        if estimate_debris:
            debris = float(regles["debrisFactor"])
            deut_in_debris = regles.get("deuteriumInDebris") == "1"
            st.caption(f"Flotte au CDR · {fmt(debris * 100)} % · deutérium {'inclus' if deut_in_debris else 'exclu'}")
            destroyed = [st.number_input(f"{res} des vaisseaux perdus", min_value=0, key=f"{prefix}_perte_{res}")
                         for res in RESOURCES]
            collected = st.slider("Part du champ effectivement récupérée (%)", 0, 100, 100, key=f"{prefix}_recycle") / 100
            recyclable = (destroyed[0], destroyed[1], destroyed[2] if deut_in_debris else 0)
            losses = metal_value(destroyed, weights) - metal_value(recyclable, weights) * debris * collected
        else:
            losses = st.number_input(f"Pertes de flotte nettes du recyclage ({unite})", min_value=0, key=f"{prefix}_pertes_{unite}")
    source = st.selectbox("Ressource convertie en lithium", (*RESOURCES, "Nourriture"), key=f"{prefix}_source")
    conversion = {"Métal": 3.0, "Cristal": 2.0, "Deutérium": 1.0, "Nourriture": 100.0}
    converter = BUILDINGS["4007"][0]
    discount = min(1.0, planets[converter].sum() * 0.0005)
    c1, c2 = st.columns(2)
    ratio_base = c1.number_input(f"Unités de {source.lower()} par lithium hors ×2", min_value=0.0,
                                 value=round(conversion[source] * (1 - discount), 5), format="%.5f",
                                 key=f"{prefix}_ratio_{source}_{discount}",
                                 help="Le taux de base tient compte des convertisseurs.")
    ratio = compte.boosters.cout_unitaire(ratio_base)
    if compte.boosters.lithium_double:
        c1.caption(f"Avec ×2 · {fmt(ratio, 5)} par lithium")
    if source == "Nourriture":
        unit = c2.number_input(f"Coût attribué à une nourriture ({unite})", min_value=0.0, value=0.0,
                               format="%.5f", key=f"{prefix}_nourriture_{unite}", help="Laisse zéro si tu convertis un surplus auquel tu n’attribues aucune valeur.")
    else:
        unit = weights[RESOURCES.index(source)]

    return scan_count, ratio, unit, fuel, losses, discount


def cadence_orion(prefix, planets, compte):
    pace = st.number_input("Missions par jour", min_value=0.0, value=1.0, step=0.5, key=f"{prefix}_cadence")
    days = st.number_input("Horizon en jours", min_value=1, value=30, key=f"{prefix}_horizon")
    production = None
    if st.checkbox("Limiter les missions au lithium produit", key=f"{prefix}_limite"):
        estimation = st.radio("Production de lithium", ["Conversion à 100 %", "Total du compte", "Un scanner de référence"],
                              key=f"{prefix}_mode_production")
        if estimation == "Conversion à 100 %":
            production = compte.production
        else:
            if estimation == "Un scanner de référence":
                level = st.number_input("Niveau du scanner de référence", 1, 150, key=f"{prefix}_ref_niveau")
                measured = st.number_input("Lithium/h de la planète hors ×2", min_value=0, key=f"{prefix}_ref_lithium")
                base = production_depuis_reference(planets["Scanner"], level, measured)
            else:
                base = st.number_input("Lithium/h du compte hors ×2", min_value=0, key=f"{prefix}_production")
            production = base * compte.boosters.facteur_lithium
        st.caption(f"Disponible · {fmt(production)} lithium/h")
    return pace, days, production


def resume_repartition(parts):
    return " · ".join(f"{nom} {fmt(part * 100, 1)} %"
                      for nom, part in zip((*RESOURCES, "Vaisseaux"), parts) if part)


def reglages_orion(prefix, regles, planets, compte, unite, mixte=True):
    frais, cadence, repartition = st.columns(3)
    with frais.popover("Frais et lithium", width="stretch"):
        couts = couts_orion(prefix, regles, planets, compte, unite)
    with cadence.popover("Cadence et durée", width="stretch"):
        rythme = cadence_orion(prefix, planets, compte)
    parts = (1, 0, 0, 0)
    if mixte:
        with repartition.popover("Répartition mixte", width="stretch"):
            st.caption("Parts du budget avant bonus. Pour saisir des pourcentages, vise un total de 100.")
            parts = [st.number_input(nom, 0.0, 100.0, float(i < 3), step=0.1, format="%.1f",
                                     key=f"{prefix}_part_{i}")
                     for i, nom in enumerate((*RESOURCES, "Vaisseaux"))]
            total = sum(parts)
            if total:
                parts = tuple(v / total for v in parts)
                st.caption(resume_repartition(parts))
        if not total:
            st.error("Ajoute au moins une part dans « Répartition mixte ».")
            st.stop()
    return couts, rythme, parts


def bilan_mission(simulation, scans, prix_lithium, frais_flotte):
    lithium = scans * simulation["scan"] + simulation["collecte"]
    return lithium, simulation["brut"] - lithium * prix_lithium - frais_flotte


def cadence_soutenable(pace, production, lithium):
    if production is not None and lithium > 0:
        return min(pace, 24 * production / lithium)
    return pace


def methode_orion():
    with st.expander("Hypothèses de calcul"):
        st.write("La moyenne donne le même poids à chaque variante. Les fréquences réelles sont inconnues. "
                 "Chaque plafond attribue tout le budget possible à une ressource. Ces plafonds ne se cumulent pas.")
        st.write("Le bonus de ressources s’ajoute à celui des bâtiments. Le bonus de vaisseaux reste multiplicatif. "
                 "Les objets sont supposés actifs pendant toute la projection. "
                 "Le ×2 réduit de moitié le coût unitaire du lithium. Les coûts du scan et de la collecte "
                 "utilisent la production de base.")
        st.write("Production horaire de base par planète = 15,36 × économie × niveau × 1,1ⁿⁱᵛᵉᵃᵘ, arrondie à l’inférieur. "
                 "Scan = production × niveau du scan / (2 × total des scanners). "
                 "Collecte solo par vague = production × niveau de mission × étoiles / (4 × total des scanners). "
                 "Le simulateur arrondit ce coût à l’unité la plus proche avant de multiplier par le nombre de vagues.")
        st.write("Budget estimé = collecte × 0,0306 × économie × (vagues + 50) / 51 × coefficient de variante "
                 "× bonus de mode et de classe. Chaque niveau spécialisé ajoute 0,2 %. "
                 "La flotte vaut 75 % de sa part du budget, au ratio d’un chasseur léger.")
        st.caption("Pour une ressource unique, le gain est arrondi à l’entier inférieur par vague. "
                   "Pour une mission mixte, les parts sont estimées sur l’ensemble de la mission. "
                   "Hors objets trouvés, expérience, artefacts et remboursements de lithium.")


def offres_personnelles(export, univers):
    """Lit seulement les offres de la sauvegarde et déduplique les scans répétés."""
    if not isinstance(export, dict) or not isinstance(export.get("data"), dict):
        raise ValueError("Format de sauvegarde inconnu.")
    offres = export["data"].get("scannedAnomalies")
    if not isinstance(offres, list):
        raise ValueError("La sauvegarde doit contenir data.scannedAnomalies.")
    codes = {univers.identifiant, f"s{univers.numero}-{univers.communaute}",
             f"{univers.numero}-{univers.communaute}", univers.api.split("/")[2]}

    def correspond(code):
        return str(code).lower().strip() in codes

    if not correspond(export.get("universe")):
        raise ValueError("Cette sauvegarde ne correspond pas à l’univers sélectionné.")
    lignes = {}
    for offre in offres:
        if not isinstance(offre, dict) or not correspond(offre.get("universe", export["universe"])):
            continue
        identifiant = offre.get("anomalyId")
        if not identifiant or type(identifiant) not in (str, int):
            continue
        mode = {"pve": "JcE", "pvp": "JcJ"}.get(str(offre.get("environment")).lower())
        genre = {"combat": "Combat", "delivery": "Livraison"}.get(str(offre.get("category")).lower())
        if not mode or not genre:
            continue
        valeurs = [offre.get(k) for k in ("level", "stars", "waves", "metal", "crystal", "deuterium")]
        if not all(type(v) in (int, float) and 0 <= v < 1e18 for v in valeurs):
            continue
        niveau, etoiles, vagues, *gains = valeurs
        if niveau < 1 or not 1 <= etoiles <= 5 or not 1 <= vagues <= 10:
            continue
        lignes[str(identifiant)] = {"Mode": mode, "Type": genre, "Niveau": niveau,
                                    "Étoiles": etoiles, "Vagues": vagues, **dict(zip(RESOURCES, gains))}
    return pd.DataFrame(lignes.values())


def historique_personnel(univers):
    with st.expander("Historique personnel"):
        fichier = st.file_uploader("Sauvegarde personnelle des anomalies (.json)", type="json",
                                   key="orion_historique", help="Le fichier doit contenir data.scannedAnomalies.")
        if fichier is None:
            return
        try:
            offres = offres_personnelles(json.loads(fichier.getvalue()), univers)
        except (ValueError, RecursionError) as erreur:
            st.warning(f"Lecture impossible. {erreur}")
            return
        if offres.empty:
            st.info("Aucune offre exploitable pour cet univers.")
            return
        st.caption(f"{len(offres)} offres uniques · Ressources annoncées au moment du scan, "
                   "avec les bonus de l’époque. Les maxima sont observés séparément.")
        colonnes = ["Mode", "Type"]
        if st.checkbox("Détailler par niveau, étoiles et vagues", key="orion_detail_historique"):
            colonnes.extend(["Niveau", "Étoiles", "Vagues"])
        groupes = offres.groupby(colonnes)[list(RESOURCES)]
        bilan = groupes.agg(["mean", "max"]).round()
        bilan.columns = [f"{nom} · {'moyenne' if stat == 'mean' else 'max. observé'}"
                         for nom, stat in bilan.columns]
        bilan.insert(0, "Offres", groupes.size())
        st.dataframe(bilan.reset_index(), hide_index=True, width="stretch")


@dataclass(frozen=True)
class Mission:
    mode: str
    genre: str
    etoiles: int
    vagues: int
    variante: Optional[Modele]

    def modeles(self, niveau):
        if self.variante:
            return [self.variante]
        genre = {"Tous": None, "Combat": "combat", "Livraison": "delivery"}[self.genre]
        return modeles_disponibles(genre, niveau)

    @property
    def difficulte(self):
        return (f"{self.etoiles} étoile{'s' if self.etoiles > 1 else ''} · "
                f"{self.vagues} vague{'s' if self.vagues > 1 else ''}")


def choix_mission(prefix, niveau):
    c1, c2, c3, c4 = st.columns(4)
    mode = c1.radio("Mode", ["JcE", "JcJ"], horizontal=True, key=f"{prefix}_mode_mission")
    genre = c2.selectbox("Type de mission", ["Tous", "Combat", "Livraison"], key=f"{prefix}_genre")
    etoiles = c3.slider("Étoiles", 1, 5, 3, key=f"{prefix}_etoiles")
    vagues = c4.slider("Vagues", 1, 10, 3, key=f"{prefix}_vagues")
    mission = Mission(mode, genre, etoiles, vagues, None)
    variantes = mission.modeles(niveau)
    options = {f"{m.nom} · ×{m.coefficient}": m for m in variantes}
    choix = st.selectbox("Variante de mission", ["Toutes les variantes", *options],
                         key=f"{prefix}_variante_{genre}")
    return replace(mission, variante=options.get(choix))


def resultats_mission(prefix, planets, capital, compte, unite, scan, niveau, mission, reglages):
    weights = compte.poids
    niveau_compte = sum(compte.scanners)
    modeles = mission.modeles(niveau)
    etoiles, vagues = mission.etoiles, mission.vagues
    couts, rythme, parts = reglages
    scan_count, ratio, unit, fuel, losses, discount = couts
    pace, days, production = rythme
    mode_code = "pvp" if mission.mode == "JcJ" else "pve"

    def projeter(cible, niveau_vise, niveau_scan):
        selection = mission.modeles(niveau_vise)
        preparation = preparer_projection(cible, niveau_scan, niveau_vise, mode_code, selection, parts)
        return projeter_profil(preparation, vagues, etoiles)

    simulation = projeter(compte, niveau, scan)
    gross = simulation["brut"]
    lithium, net = bilan_mission(simulation, scan_count, ratio * unit, fuel * weights[2] + losses)
    pace = cadence_soutenable(pace, production, lithium)
    daily = pace * net
    moyenne = len(modeles) > 1

    st.subheader("Gains moyens par mission" if moyenne else "Gains par mission",
                 help="Moyenne à poids égaux. Les plafonds par ressource ne se cumulent pas.")
    if not moyenne and modeles[0].profil == "mixte":
        st.caption(f"Répartition simulée · {resume_repartition(parts)}")
    if any(m.profil != "flotte" for m in modeles):
        for col, res, gain, limite in zip(st.columns(3), RESOURCES, simulation["ressources"], simulation["limites"]):
            with col.container(border=True):
                st.metric(res, fmt(gain))
                st.caption(f"Plafond estimé · {fmt(limite)}")
    if simulation["vaisseaux"]:
        st.write(f"Vaisseaux récupérés · **{fmt(simulation['vaisseaux'])} {unite}**")
    elif compte.boosters.vaisseaux:
        st.caption("Bonus vaisseaux sans effet sur cette sélection.")
    if moyenne:
        st.caption(f"Meilleur brut · {fmt(simulation['meilleur'])} {unite} · {simulation['variante']}")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Gain brut · {unite}", fmt(gross), border=True)
    c2.metric("Lithium nécessaire", fmt(lithium), border=True,
              help=f"Par scan · {fmt(simulation['scan'])} — Collecte · {fmt(simulation['collecte'])}")
    c3.metric(f"Gain net · {unite}", fmt(net), border=True,
              help=f"Lithium · {fmt(lithium * ratio * unit)} — Vol · {fmt(fuel * weights[2])} — Pertes · {fmt(losses)}")

    st.subheader("Amortissement", help="Le solde déduit le coût des bâtiments du gain net cumulé.")
    st.caption(f"{fmt(pace, 2)} missions/j · {days} jours · {unite}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Gain net par jour", fmt(daily))
    c2.metric(f"Solde à {days} j", fmt(days * daily - capital))
    payback = f"{fmt(ceil(capital / daily))} jours" if daily > 0 else "Non atteint"
    objectif = f"Objectif sur {days} jours · {fmt(capital / days)} {unite} nets par jour."
    if net > 0:
        objectif += f" Il faut {fmt(ceil(capital / net))} missions pour couvrir l’investissement."
    c3.metric("Amortissement du compte", payback, help=objectif)
    if moyenne:
        with st.expander("Comparer les variantes"):
            lignes = []
            for variante in modeles:
                profil = preparer_projection(compte, scan, niveau, mode_code, [variante], parts)
                detail = projeter_profil(profil, vagues, etoiles)
                lignes.append({"Variante": variante.nom, "Coefficient": variante.coefficient,
                               **dict(zip(RESOURCES, detail["ressources"])),
                               "Vaisseaux": detail["vaisseaux"], "Gain brut": detail["brut"]})
            st.dataframe(pd.DataFrame(lignes).round(), hide_index=True, width="stretch")

    with st.expander("Un niveau de plus serait-il rentable ?"):
        name = st.selectbox("Bâtiment à améliorer", [label for label, _ in BUILDINGS.values()],
                            key=f"{prefix}_batiment")
        tech = next(code for code, (label, _) in BUILDINGS.items() if label == name)
        base = BUILDINGS[tech][1]
        planet_index = st.selectbox("Planète à améliorer", list(planets.index),
                                    format_func=lambda i: f"{planets.loc[i, 'Planète']} · niveau {planets.loc[i, name]}",
                                    key=f"{prefix}_cible")
        current = planets.loc[planet_index, name]
        next_level = int(current) + 1
        upgrade = metal_value(level_cost(base, next_level), weights)
        st.write(f"Le niveau {next_level} coûte **{fmt(upgrade)} {unite}**. Pour le rentabiliser en {days} jours, il doit ajouter **{fmt(upgrade / days, 2)} {unite} par jour** aux gains actuels.")
        if tech in ("4002", "4005"):
            st.caption("Ce module agit sur le lithium trouvé ou les récompenses de formes de vie, exclus de la valorisation.")
        else:
            upgraded = compte.modules.copy()
            upgraded[tech] += 1
            next_scan = scan + int(tech == "45" and scan == niveau_compte)
            next_mission = niveau + int(next_scan > scan and niveau == scan)
            scanners = list(compte.scanners)
            if tech == "45":
                scanners[planet_index] += 1
            futur_compte = replace(compte, scanners=tuple(scanners), modules=upgraded)
            future = projeter(futur_compte, next_mission, next_scan)
            future_ratio = ratio
            if tech == "4007" and discount < 1:
                future_ratio *= max(0, 1 - upgraded[tech] * 0.0005) / (1 - discount)
            future_lithium = future["scan"] * scan_count + future["collecte"]
            extra = (future["brut"] - gross) - unit * (future_lithium * future_ratio - lithium * ratio)
            extra_daily = pace * extra
            st.write(f"À cadence et frais de flotte identiques · **{fmt(extra, 2)} {unite} supplémentaires "
                     f"par mission**, soit **{fmt(extra_daily, 2)} par jour**.")
            if extra_daily > 0:
                st.write(f"Amortissement estimé de ce seul niveau · **{fmt(ceil(upgrade / extra_daily))} jours**.")
    return simulation


def orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    st.title("Missions Orion")
    planets, capital, compte, unite = compte_orion(univers, regles)
    niveau_compte = sum(compte.scanners)
    if not niveau_compte:
        st.info("Renseigne ton scanner ou importe ton compte OGLight.")
        historique_personnel(univers)
        return
    st.subheader("Mission")
    scan, niveau = niveaux_mission(prefix, niveau_compte)
    mission = choix_mission(prefix, niveau)
    mixte = any(m.profil == "mixte" for m in mission.modeles(niveau))
    reglages = reglages_orion(prefix, regles, planets, compte, unite, mixte)
    resultats_mission(prefix, planets, capital, compte, unite, scan, niveau, mission, reglages)
    historique_personnel(univers)
    methode_orion()
