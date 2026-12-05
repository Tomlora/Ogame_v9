"""Empirical projections from the bundled OStatsSync mission and scan observations."""
import json
from pathlib import Path

import numpy as np
import pandas as pd


RES_FIELDS = ["reward_metal", "reward_crystal", "reward_deuterium"]
SHIP_FIELDS = ["ships_metal", "ships_crystal", "ships_deuterium"]
RESOURCE_MODULES = ["4003", "4004", "4006"]


def charger_releves():
    data = json.loads(Path(__file__).with_name("orion_observations.json").read_text(encoding="utf-8"))
    return pd.DataFrame(data["missions"]), pd.DataFrame(data["scans"])


def facteur_general(mode, general, renforcement=0):
    bonus = 1.0 if mode == "pvp" else 0.5
    return 1 + general * bonus * (1 + renforcement / 100)


def coefficients_mission(rows, values):
    """Estimate level, wave and star effects, controlling for the mission mix."""
    features = np.column_stack((
        np.ones(len(rows)), np.log(rows.level), np.log(rows.waves), np.log(rows.stars),
        rows["mode"] == "pvp", rows.kind == "combat", rows.player_class == 2,
    ))
    return np.linalg.lstsq(features, np.log(values), rcond=None)[0][1:4]


def voisins(rows, niveau):
    distance = np.abs(np.log(rows.level / niveau))
    # Keep nearby reports first. At a sparse level use the nearest available report.
    limit = max(np.log(1.5), distance.min())
    return rows.loc[distance[distance <= limit].nsmallest(9).index]


def ajustement(sample, niveau, vagues, etoiles, coefficients):
    ratios = np.array([niveau, vagues, etoiles]) / sample[["level", "waves", "stars"]].to_numpy()
    return np.exp(np.log(ratios) @ coefficients)


def preparer_projection(missions, scans, niveau, mode, kind, general, renforcement, modules, weights,
                        *, niveau_scan=None):
    """Fit once per family, using one wave and one star as the reference profile."""
    if niveau < 1:
        raise ValueError("Le niveau de mission doit être positif.")
    base = missions.copy()
    # Remove the recorded modules and standard General bonus before applying the
    # simulated account's bonuses. The dataset does not report Mecha enhancement.
    ref_class = np.where(base.player_class == 2, np.where(base["mode"] == "pvp", 2, 1.5), 1)
    for field, module in zip(RES_FIELDS + SHIP_FIELDS, RESOURCE_MODULES + ["4001"] * 3):
        base[field] = base[field] / ((1 + 0.002 * base[module]) * ref_class)
    reference_msu = (base[RES_FIELDS].to_numpy() + base[SHIP_FIELDS].to_numpy()) @ [1, 1.5, 3]
    positive = reference_msu > 0
    coefficients = coefficients_mission(base[positive], reference_msu[positive])
    pool = base[base["mode"] == mode]
    if kind:
        pool = pool[pool.kind == kind]
    sample = voisins(pool, niveau)
    scale = ajustement(sample, niveau, 1, 1, coefficients)
    scale *= facteur_general(mode, general, renforcement)
    payout = sample[RES_FIELDS].to_numpy() * scale[:, None]
    payout *= [1 + 0.002 * modules[code] for code in RESOURCE_MODULES]
    ships = sample[SHIP_FIELDS].to_numpy() @ weights * scale * (1 + 0.002 * modules["4001"])
    gross = payout @ weights + ships

    confirmed = base[base.claim_lithium > 0]
    claim_coefficients = coefficients_mission(confirmed, confirmed.claim_lithium)
    paid_pool = pool[pool.claim_lithium > 0]
    paid = voisins(paid_pool, niveau)
    claim = (paid.claim_lithium * ajustement(paid, niveau, 1, 1, claim_coefficients)).mean()
    # Interpolate scan quotes in log space. Beyond observations, continue the
    # overall fitted trend from the boundary instead of extending a local jump.
    levels, prices = np.log(scans.level), np.log(scans["median"])
    if niveau_scan is None:
        niveau_scan = niveau
    if niveau_scan < 1:
        raise ValueError("Le niveau de scan doit être positif.")
    target = np.log(niveau_scan)
    boundary = np.clip(target, levels.min(), levels.max())
    scan = np.exp(np.interp(boundary, levels, prices)
                  + (target - boundary) * np.polyfit(levels, prices, 1)[0])
    reference = {
        "ressources": payout.mean(axis=0), "vaisseaux": ships.mean(), "brut": gross.mean(),
        "quartiles": np.quantile(gross, [0.25, 0.75]), "collecte": claim, "scan": scan,
        "n": len(sample), "n_collecte": len(paid), "min": int(sample.level.min()),
        "max": int(sample.level.max()), "extrapole": not pool.level.min() <= niveau <= pool.level.max(),
        "scan_extrapole": not scans.level.min() <= niveau_scan <= scans.level.max(),
        "collecte_extrapolee": not paid_pool.level.min() <= niveau <= paid_pool.level.max(),
    }
    return reference, coefficients[1:], claim_coefficients[1:]


def projeter_profil(preparation, vagues, etoiles):
    reference, (gain_vagues, gain_etoiles), (cout_vagues, cout_etoiles) = preparation
    facteur_gain = vagues ** gain_vagues * etoiles ** gain_etoiles
    return {
        **reference,
        **{key: reference[key] * facteur_gain for key in ("ressources", "vaisseaux", "brut", "quartiles")},
        "collecte": reference["collecte"] * vagues ** cout_vagues * etoiles ** cout_etoiles,
    }


def projection_mission(missions, scans, niveau, mode, kind, general, renforcement, modules, weights,
                       vagues, etoiles, *, niveau_scan=None):
    preparation = preparer_projection(missions, scans, niveau, mode, kind, general, renforcement, modules, weights,
                                      niveau_scan=niveau_scan)
    return projeter_profil(preparation, vagues, etoiles)
