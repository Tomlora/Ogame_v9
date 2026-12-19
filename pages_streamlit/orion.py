import json
from dataclasses import replace
from math import ceil

import pandas as pd
import streamlit as st

from pages_streamlit.univers import univers_export_oglight
from pages_streamlit.orion_projection import (
    Compte, modeles_disponibles, preparer_projection, projeter_profil,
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
        # Garder notamment les scanners réels quand seul un module a été ajusté.
        resultat = pd.DataFrame(rows)
        modifies = {name: total for name, total in target.items() if total != resultat[name].sum()}
        if modifies:
            resultat[list(modifies)] = repartition_equilibree(modifies, count)[list(modifies)]
        return resultat, bool(modifies) and count > 1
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


def cadence_orion(prefix, planets, minimum, production_max):
    c1, c2 = st.columns(2)
    pace = c1.number_input("Missions de ce type par jour", min_value=0.0, value=1.0, step=0.5, key=f"{prefix}_cadence")
    days = c2.number_input("Horizon en jours", min_value=1, value=30, key=f"{prefix}_horizon")
    production = None
    if st.checkbox("Limiter la cadence à la production de lithium du compte", key=f"{prefix}_limite"):
        estimation = st.radio("Production de lithium", ["Conversion à 100 %", "Total affiché en jeu", "Estimer depuis un scanner"],
                              horizontal=True, key=f"{prefix}_mode_production")
        if estimation == "Conversion à 100 %":
            production = production_max
        elif estimation == "Estimer depuis un scanner":
            st.caption("Prends une planète de ce compte comme référence. La projection utilise la progression "
                       "niveau × 1,1ⁿⁱᵛᵉᵃᵘ et suppose la même charge de conversion sur les autres planètes.")
            if minimum:
                st.caption("La projection de lithium utilise aussi la répartition équilibrée des scanners.")
            c1, c2 = st.columns(2)
            level = c1.number_input("Niveau du scanner de référence", 1, 150, key=f"{prefix}_ref_niveau")
            measured = c2.number_input("Lithium par heure sur la planète de référence", min_value=0,
                                       key=f"{prefix}_ref_lithium")
            production = production_depuis_reference(planets["Scanner"], level, measured)
            st.write(f"Production estimée du compte · **{fmt(production)} lithium/h**.")
        else:
            production = st.number_input("Production effective de lithium par heure", min_value=0, key=f"{prefix}_production",
                                         help="Recopie la production totale du compte dans cet univers, avec les charges de conversion et les bonus actifs.")
    return pace, days, production


def bilan_mission(simulation, scans, prix_lithium, frais_flotte):
    lithium = scans * simulation["scan"] + simulation["collecte"]
    return lithium, simulation["brut"] - lithium * prix_lithium - frais_flotte


def cadence_soutenable(pace, production, lithium):
    if production is not None and lithium > 0:
        return min(pace, 24 * production / lithium)
    return pace


def creer_compte(planets, regles, weights, general, renforcement):
    modules = {code: int(planets[name].sum()) for code, (name, _) in BUILDINGS.items()}
    return Compte(tuple(planets["Scanner"]), int(regles["speed"]), modules, weights, general, renforcement)


def repartition_mixte(prefix):
    with st.expander("Répartition des récompenses mixtes"):
        st.caption("Par défaut, le budget est partagé en trois parts de même valeur. "
                   "Modifie les parts pour simuler une autre répartition.")
        parts = [col.number_input(f"Parts · {nom}", 0, 100, int(i < 3), key=f"{prefix}_part_{i}")
                 for i, (col, nom) in enumerate(zip(st.columns(4), (*RESOURCES, "Vaisseaux")))]
        total = sum(parts)
        if not total:
            st.error("Attribue au moins une part à une ressource ou aux vaisseaux.")
            st.stop()
        return tuple(v / total for v in parts)


def methode_orion(compte, minimum):
    repartition = " · Répartition équilibrée pour les totaux saisis" if minimum else ""
    st.caption(f"Production théorique à pleine charge · {fmt(compte.production)} lithium/h{repartition}")
    with st.expander("Hypothèses de calcul"):
        st.write("Chaque planète produit 15,36 × économie × niveau du scanner × 1,1ⁿ lithium/h, "
                 "arrondi à l’entier inférieur. Un scan au niveau maximal coûte une demi-heure de production. "
                 "Le coût décroît proportionnellement au niveau choisi.")
        st.write("Pour la collecte complète, on multiplie la production horaire par le niveau de mission, "
                 "les étoiles et les vagues, puis on divise par quatre fois le total des scanners. "
                 "Cette estimation a surtout été testée sur des livraisons à économie ×10.")
        st.write("Le budget estimé vaut le coût de collecte × 0,0306 × économie × (vagues + 50) / 51 "
                 "× coefficient de la variante × bonus de mode et de classe. Chaque niveau spécialisé "
                 "ajoute 0,2 % à sa ressource. Le taux d’échange choisi intervient après le calcul des quantités.")
        st.caption("La simulation suppose une collecte complète en solo. Les vaisseaux sont estimés à 75 % "
                   "du budget qui leur est attribué, avec le rapport métal/cristal d’un chasseur léger. "
                   "Objets, expérience, artefacts et remboursements de lithium sont exclus.")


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
    with st.expander("Mes offres de scan · facultatif"):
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


def orion(univers, regles):
    prefix = f"orion_{univers.identifiant}"
    st.title("Missions Orion")
    planets, minimum, capital, weights, unite = compte_orion(univers, regles)
    historique_personnel(univers)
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
    compte = creer_compte(planets, regles, weights, general, renforcement)
    type_mission = {"Tous": None, "Combat": "combat", "Livraison": "delivery"}[genre]
    variantes = modeles_disponibles(type_mission, niveau)
    options = {f"{m.nom} · ×{m.coefficient}": m for m in variantes}
    choix = st.selectbox("Variante de mission", ["Toutes les variantes", *options],
                         key=f"{prefix}_variante_{genre}")
    modeles = [options[choix]] if choix in options else variantes
    parts = repartition_mixte(prefix) if any(m.profil == "mixte" for m in modeles) else (1, 0, 0, 0)
    mode_code = "pvp" if mode == "JcJ" else "pve"

    def projeter(cible, niveau_vise, niveau_scan):
        selection = modeles if choix in options else modeles_disponibles(type_mission, niveau_vise)
        preparation = preparer_projection(cible, niveau_scan, niveau_vise, mode_code, selection, parts)
        return projeter_profil(preparation, vagues, etoiles)

    simulation = projeter(compte, niveau, scan)
    methode_orion(compte, minimum)
    moyenne = len(modeles) > 1
    st.subheader("Gains moyens par variante" if moyenne else "Récompense simulée")
    if moyenne:
        st.caption(f"Les {len(modeles)} variantes comptent chacune une fois. Leur fréquence réelle au scanner "
                   "reste inconnue. Le calcul de rentabilité utilise cette moyenne.")
    if any(m.profil != "flotte" for m in modeles):
        for col, res, gain, limite in zip(st.columns(3), RESOURCES, simulation["ressources"], simulation["limites"]):
            with col.container(border=True):
                st.metric(res, fmt(gain))
                st.caption(f"Plafond du modèle · {fmt(limite)}")
        if any(m.profil == "mixte" for m in modeles):
            st.caption("Les plafonds supposent que tout le budget d’une offre mixte va à une seule ressource. "
                       "Ces limites ne se cumulent pas. La répartition réellement possible dépend de la mission.")
    if simulation["vaisseaux"]:
        st.write(f"Vaisseaux récupérés · **{fmt(simulation['vaisseaux'])} {unite}** au coût de construction estimé.")
    if moyenne:
        st.write(f"Meilleur gain brut simulé · **{fmt(simulation['meilleur'])} {unite}** "
                 f"({simulation['variante']})")
        with st.expander("Comparer les variantes de la mission"):
            lignes = []
            for variante in modeles:
                profil = preparer_projection(compte, scan, niveau, mode_code, [variante], parts)
                detail = projeter_profil(profil, vagues, etoiles)
                lignes.append({"Variante": variante.nom, "Coefficient": variante.coefficient,
                               **dict(zip(RESOURCES, detail["ressources"])),
                               "Vaisseaux": detail["vaisseaux"], "Gain brut": detail["brut"]})
            st.dataframe(pd.DataFrame(lignes).round(), hide_index=True, width="stretch")
    with st.expander("Frais de mission et conversion du lithium"):
        scan_count, ratio, unit, fuel, losses, discount = couts_orion(prefix, regles, planets, weights, unite)
    st.caption(f"Scan niveau {scan} · {fmt(simulation['scan'])} lithium par scan. "
               f"Collecte complète de niveau {niveau} · {fmt(simulation['collecte'])} lithium.")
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
        pace, days, production = cadence_orion(prefix, planets, minimum, compte.production)
    pace = cadence_soutenable(pace, production, lithium)
    if production is not None:
        st.caption(f"Cadence soutenable hors stock initial, en missions par jour · {fmt(pace, 2)}")
    daily = pace * net
    if minimum:
        st.caption("Les totaux saisis sont répartis au plus près de la moyenne pour calculer les coûts et les gains.")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Gain net par jour · {unite}", fmt(daily))
    c2.metric(f"Solde à {days} j après investissement", fmt(days * daily - capital))
    payback = "Aucun capital saisi"
    if capital > 0:
        payback = f"{fmt(ceil(capital / daily))} jours" if daily > 0 else "Non atteint"
    c3.metric("Amortissement du compte", payback)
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
