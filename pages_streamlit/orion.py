import json
from math import ceil

import pandas as pd
import streamlit as st

from pages_streamlit.univers import univers_export_oglight
from pages_streamlit.orion_projection import charger_releves, projection_mission


# Game IDs and level-one M/C/D costs from ProxyForGame's costs-techs.json.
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


def niveaux_compte(univers):
    prefix = f"orion_{univers.identifiant}"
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
    count = st.number_input("Nombre de planètes", 1, 18, value=account["nombre"], key=f"{key}_nombre")
    account["nombre"] = count
    mode = st.radio("Saisie des niveaux", ["Totaux du compte", "Par planète"], horizontal=True,
                    key=f"{key}_mode")
    rows = account["planètes"][:count]
    aggregated = mode == "Totaux du compte"
    if aggregated:
        if "totaux" not in account or (source != "manuel" and account.get("nombre_total") != count):
            account["nombre_total"] = count
            for name in blank:
                st.session_state.pop(f"{key}_totaux_{name}", None)
            account["totaux"] = {name: sum(row[name] for row in rows) for name in blank}
        target = account["totaux"]
        row_key = "totaux"
        st.caption("Saisis la somme des niveaux de chaque bâtiment sur toutes tes planètes. "
                   "Lorsque la répartition est inconnue, le coût affiché est le minimum compatible avec ces totaux.")
    else:
        index = st.selectbox("Planète à renseigner", range(count),
                             format_func=lambda i: rows[i]["Planète"], key=f"{key}_planete")
        if source != "manuel":
            account.pop("totaux", None)
        target = rows[index]
        row_key = str(index)
    columns = st.columns(4)
    for i, name in enumerate(blank):
        target[name] = columns[i % 4].number_input(
            name, min_value=0, max_value=2700 if aggregated else 150,
            value=target[name], key=f"{key}_{row_key}_{name}")
    if aggregated:
        if max(target.values()) > 150 * count:
            st.error("Un total dépasse 150 niveaux par planète. Vérifie le total ou le nombre de planètes.")
            st.stop()
        if all(target[name] == sum(row[name] for row in rows) for name in blank):
            return pd.DataFrame(rows), False
        return repartition_equilibree(target, count), count > 1
    with st.expander("Tous les niveaux du compte"):
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    return pd.DataFrame(rows), False


def compte_orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    st.caption(f"{univers} · Économie ×{regles['speed']} · Flottes pacifiques ×{regles['speedFleetPeaceful']} "
               f"· Guerre ×{regles['speedFleetWar']} · Stationnement ×{regles['speedFleetHolding']}")
    equivalent = st.toggle("Afficher en équivalent métal", key=f"{prefix}_equivalent")
    weights = (1, 1, 1)
    if equivalent:
        with st.expander("Taux d’échange"):
            c, d = st.columns(2)
            weights = (1, c.number_input("Valeur du cristal en métal", 0.01, value=1.5, key=f"{prefix}_cristal"),
                       d.number_input("Valeur du deutérium en métal", 0.01, value=3.0, key=f"{prefix}_deut"))
    else:
        st.caption("Les totaux additionnent métal, cristal et deutérium à raison d’une unité chacun. "
                   "Les vaisseaux sont comptés à leur coût de construction.")
    with st.expander("Niveaux des bâtiments et import OGLight", expanded=True):
        planets, minimum = niveaux_compte(univers)
    totals = building_investment(planets)
    capital = sum(metal_value(values, weights) for values in totals.values())
    st.markdown("**Investissement minimal**" if minimum else "**Investissement du compte**")
    if equivalent:
        st.metric("Équivalent métal", fmt(capital))
    else:
        for i, (col, name) in enumerate(zip(st.columns(3), RESOURCES)):
            col.metric(name, fmt(sum(values[i] for values in totals.values())), border=True)
    with st.expander("Coût par bâtiment"):
        detail = pd.DataFrame.from_dict(totals, orient="index", columns=RESOURCES)
        if equivalent:
            detail["Éq. métal"] = [metal_value(values, weights) for values in totals.values()]
        st.dataframe(detail.apply(lambda column: column.map(fmt)))
    st.caption("Estimation au tarif de construction de base, hors réductions et démolitions passées.")

    return planets, minimum, capital, weights, "éq. métal" if equivalent else "ressources"


def niveaux_mission(prefix, niveau_compte):
    c1, c2 = st.columns(2)
    scan = c1.number_input("Niveau du scan lancé", 1, niveau_compte, value=niveau_compte,
                           key=f"{prefix}_scan_cible_{niveau_compte}",
                           help="Ce niveau sert à estimer le coût du scan en lithium.")
    mission = c2.number_input("Niveau de la mission trouvée", min_value=1, value=scan,
                              key=f"{prefix}_anomalie_{scan}",
                              help="Niveau indiqué sur l’anomalie. Il sert à estimer les gains et le coût de collecte.")
    return scan, mission


def classe_orion(prefix):
    c1, c2 = st.columns(2)
    general = c1.checkbox("Classe Général", key=f"{prefix}_general")
    renforcement = c2.number_input("Renforcement du Général par les formes de vie (%)",
                                   min_value=0.0, disabled=not general, key=f"{prefix}_renforcement")
    return general, renforcement


def couts_orion(prefix, regles, planets, weights, unite):
    scan_count = st.number_input("Scans imputés par mission", min_value=0.0, value=1.0, step=0.25,
                                 key=f"{prefix}_nombre_scans",
                                 help="Compte les relances. Exemple · 0,5 si tu joues deux missions par scan.")
    st.caption("Le carburant et les pertes sont facultatifs. À zéro, le gain net déduit uniquement le coût du lithium.")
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
    ratio = c1.number_input(f"Unités de {source.lower()} par lithium", min_value=0.0,
                            value=round(conversion[source] * (1 - discount), 5), format="%.5f",
                            key=f"{prefix}_ratio_{source}_{discount}",
                            help="Estimation avec les convertisseurs du compte. Tu peux reprendre le rapport consommation / production indiqué en jeu.")
    if source == "Nourriture":
        unit = c2.number_input(f"Coût attribué à une nourriture ({unite})", min_value=0.0, value=0.0,
                               format="%.5f", key=f"{prefix}_nourriture_{unite}", help="Laisse zéro si tu convertis un surplus auquel tu n’attribues aucune valeur.")
    else:
        unit = weights[RESOURCES.index(source)]

    return scan_count, ratio, unit, fuel, losses, discount


def cadence_orion(prefix, planets, minimum):
    c1, c2 = st.columns(2)
    pace = c1.number_input("Missions de ce type par jour", min_value=0.0, value=1.0, step=0.5, key=f"{prefix}_cadence")
    days = c2.number_input("Horizon en jours", min_value=1, value=30, key=f"{prefix}_horizon")
    production = None
    cadence_estimee = False
    if st.checkbox("Limiter la cadence à la production de lithium du compte", key=f"{prefix}_limite"):
        estimation = st.radio("Production de lithium", ["Total affiché en jeu", "Estimer depuis un scanner"],
                              horizontal=True, key=f"{prefix}_mode_production")
        if estimation == "Estimer depuis un scanner":
            st.caption("Prends une planète de ce compte comme référence. La projection utilise la progression "
                       "niveau × 1,1ⁿⁱᵛᵉᵃᵘ et suppose la même charge de conversion sur les autres planètes.")
            if minimum:
                st.caption("La projection de lithium utilise aussi la répartition équilibrée des scanners.")
                cadence_estimee = True
            c1, c2 = st.columns(2)
            level = c1.number_input("Niveau du scanner de référence", 1, 150, key=f"{prefix}_ref_niveau")
            measured = c2.number_input("Lithium par heure sur la planète de référence", min_value=0,
                                       key=f"{prefix}_ref_lithium")
            production = production_depuis_reference(planets["Scanner"], level, measured)
            st.write(f"Production estimée du compte · **{fmt(production)} lithium/h**.")
        else:
            production = st.number_input("Production effective de lithium par heure", min_value=0, key=f"{prefix}_production",
                                         help="Recopie la production totale du compte dans cet univers, avec les charges de conversion et les bonus actifs.")
    return pace, days, production, cadence_estimee


def bilan_mission(simulation, scans, prix_lithium, frais_flotte):
    lithium = scans * simulation["scan"] + simulation["collecte"]
    return lithium, simulation["brut"] - lithium * prix_lithium - frais_flotte


def cadence_soutenable(pace, production, lithium):
    if production is not None and lithium > 0:
        return min(pace, 24 * production / lithium)
    return pace


def orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    st.title("Missions Orion")
    planets, minimum, capital, weights, unite = compte_orion(univers, regles)
    st.subheader("Gains potentiels d’une mission")
    niveau_compte = int(planets["Scanner"].sum())
    if not niveau_compte:
        st.info("Renseigne au moins un niveau de scanner pour simuler ta première mission.")
        return
    scan, niveau = niveaux_mission(prefix, niveau_compte)
    c2, c3 = st.columns(2)
    mode = c2.radio("Mode", ["JcE", "JcJ"], horizontal=True, key=f"{prefix}_mode_mission")
    genre = c3.selectbox("Type de mission", ["Tous", "Combat", "Livraison"], key=f"{prefix}_genre")
    c1, c2 = st.columns(2)
    etoiles = c1.slider("Difficulté (étoiles)", 1, 5, 3, key=f"{prefix}_etoiles")
    vagues = c2.slider("Nombre de vagues de la mission", 1, 10, 3, key=f"{prefix}_vagues")
    general, renforcement = classe_orion(prefix)
    modules = {code: int(planets[name].sum()) for code, (name, _) in BUILDINGS.items()}
    missions, scans = charger_releves()
    def projeter(niveau_vise, niveaux_modules, niveau_scan):
        return projection_mission(missions, scans, niveau_vise, "pvp" if mode == "JcJ" else "pve",
                                  {"Tous": None, "Combat": "combat", "Livraison": "delivery"}[genre],
                                  general, renforcement, niveaux_modules, weights, vagues, etoiles, niveau_scan=niveau_scan)

    simulation = projeter(niveau, modules, scan)
    st.caption("Projection des ressources collectées après mission. Les rapports utilisés ne contiennent pas le montant théorique annoncé avant le départ.")
    if simulation["n"] == 1:
        st.warning(f"Un seul rapport retenu, au niveau {simulation['min']}. La répartition entre métal, cristal et deutérium repose entièrement sur cette collecte.")
    c1, c2, c3 = st.columns(3)
    for col, res, gain in zip((c1, c2, c3), RESOURCES, simulation["ressources"]):
        col.metric(f"{res} moyen par mission", fmt(gain))
    st.write(f"Vaisseaux récupérés, valorisés au coût de construction · **{fmt(simulation['vaisseaux'])} {unite}** en moyenne.")
    low, high = simulation["quartiles"]
    st.caption(f"Estimation sur {simulation['n']} missions avec collecte, du niveau {simulation['min']} au niveau {simulation['max']}.")
    if simulation["n"] >= 4:
        st.caption(f"La moitié centrale des gains bruts ajustés se situe entre {fmt(low)} et {fmt(high)} {unite}.")
    else:
        st.caption("Peu de missions comparables à ce niveau. L’estimation est particulièrement incertaine.")
    if simulation["extrapole"]:
        st.warning("Niveau hors des observations de ce type de mission. La projection prolonge la tendance mesurée.")
    with st.expander("Comment les gains sont estimés"):
        st.write("Les rapports OStatsSync avec collecte enregistrée et bâtiments connus servent de référence. "
                 "Le simulateur retient jusqu’à neuf missions de niveau proche, du mode et du type choisis. "
                 "Il ajuste leurs gains au niveau, aux étoiles et au nombre de vagues du scénario selon les "
                 "progressions mesurées, puis applique les modules et la classe du compte.")
        st.write("Sur les 71 rapports retenus, en retirant chaque mission avant de prédire son gain brut, "
                 "l’écart absolu médian est de 38 % (type Combat/Livraison laissé sur « Tous »). "
                 "La fourchette affichée décrit les exemples ajustés du scénario.")
        st.caption("La source regroupe les univers et ne détaille pas le renforcement Général des témoins. "
                   "La vitesse économique et les points du top 1 ne sont pas appliqués une seconde fois aux gains. "
                   "Les gains supposent une collecte et valorisent les ressources et les vaisseaux. "
                   "Les collectes manquées, les objets, les artefacts et l’expérience sont hors projection. "
                   "[Observations OStatsSync · extrait du 5 décembre 2026](https://sync.ostats.eu/en/orion-research)")
    with st.expander("Frais de mission et conversion du lithium"):
        scan_count, ratio, unit, fuel, losses, discount = couts_orion(prefix, regles, planets, weights, unite)
    st.caption(f"Scan estimé · {fmt(simulation['scan'])} lithium par scan. "
               f"Collecte estimée · {fmt(simulation['collecte'])} lithium à partir de "
               f"{simulation['n_collecte']} missions dont la dépense est connue.")
    if simulation["scan_extrapole"] or simulation["collecte_extrapolee"]:
        st.caption("Au moins un coût en lithium est extrapolé au-delà des niveaux relevés.")
    gross = simulation["brut"]
    lithium, net = bilan_mission(simulation, scan_count, ratio * unit, fuel * weights[2] + losses)
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Gain brut · {unite}", fmt(gross), border=True)
    c2.metric("Lithium nécessaire", fmt(lithium), border=True)
    c3.metric(f"Gain net par mission · {unite}", fmt(net), border=True)
    st.caption(f"Coûts en {unite} · lithium {fmt(lithium * ratio * unit)} · "
               f"carburant {fmt(fuel * weights[2])} · pertes {fmt(losses)}.")

    st.subheader("Amortissement")
    with st.expander("Cadence et horizon de projection"):
        pace, days, production, cadence_estimee = cadence_orion(prefix, planets, minimum)
    pace = cadence_soutenable(pace, production, lithium)
    if production is not None:
        st.caption(f"Cadence soutenable hors stock initial, en missions par jour · {fmt(pace, 2)}")
    daily = pace * net
    borne_amortissement = minimum and not cadence_estimee
    if borne_amortissement:
        st.caption("Le délai indiqué est le plus court compatible avec les niveaux totaux. Le solde projeté suppose cette même répartition équilibrée.")
    elif cadence_estimee:
        st.caption("Le délai et le solde sont estimés pour la répartition équilibrée des scanners.")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Gain net par jour · {unite}", fmt(daily))
    c2.metric(f"Solde {'maximal ' if borne_amortissement else ''}à {days} j après investissement", fmt(days * daily - capital))
    payback = "Aucun capital saisi"
    if capital > 0:
        payback = f"{fmt(ceil(capital / daily))} jours" if daily > 0 else "Non atteint"
    c3.metric("Délai minimal d’amortissement" if borne_amortissement else "Amortissement du compte", payback)
    if capital > 0:
        st.write(f"Pour couvrir cet investissement en {days} jours, il faut dégager "
                 f"**{fmt(capital / days)} {unite} nets par jour**.")
    if capital > 0 and net > 0:
        st.caption(f"Il faut {fmt(ceil(capital / net))} missions identiques pour couvrir les bâtiments en place.")
    st.caption("Projection à partir de zéro gain cumulé. La cadence suppose que les ressources et les flottes nécessaires sont disponibles.")

    with st.expander("Un niveau de plus serait-il rentable ?"):
        name = st.selectbox("Bâtiment à améliorer", [label for label, _ in BUILDINGS.values()],
                            key=f"{prefix}_batiment")
        tech = next(code for code, (label, _) in BUILDINGS.items() if label == name)
        base = BUILDINGS[tech][1]
        if minimum:
            current = st.number_input("Niveau actuel sur la planète à améliorer", min_value=0,
                                      max_value=min(150, int(planets[name].sum())),
                                      key=f"{prefix}_niveau_cible_{name}",
                                      help="Le prochain niveau dépend du bâtiment sur cette planète.")
        else:
            planet_index = st.selectbox("Planète à améliorer", list(planets.index),
                                        format_func=lambda i: str(planets.loc[i, "Planète"]), key=f"{prefix}_cible")
            current = planets.loc[planet_index, name]
        next_level = int(current) + 1
        upgrade = metal_value(level_cost(base, next_level), weights)
        st.write(f"Le niveau {next_level} coûte **{fmt(upgrade)} {unite}**. Pour le rentabiliser en {days} jours, il doit ajouter **{fmt(upgrade / days, 2)} {unite} par jour** aux gains actuels.")
        if tech in ("4002", "4005"):
            st.caption("Ce module agit sur le lithium trouvé ou les récompenses de formes de vie, exclus de la valorisation.")
        else:
            upgraded = modules.copy()
            upgraded[tech] += 1
            next_scan = scan + int(tech == "45" and scan == niveau_compte)
            next_mission = niveau + int(next_scan > scan and niveau == scan)
            future = projeter(next_mission, upgraded, next_scan)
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
