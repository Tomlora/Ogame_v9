"""Simulation locale des offres Orion et de leur coût en lithium."""
from dataclasses import dataclass
from math import floor

import numpy as np


# Les taux choisis par le joueur ne servent qu'à valoriser les gains finaux.
TAUX = np.array([1., 1.5, 3.])
MODULES = ("4003", "4004", "4006")


@dataclass(frozen=True)
class Modele:
    nom: str
    coefficient: int
    profil: str = "mixte"
    niveau_min: int = 1


RESSOURCES_SEULES = (
    Modele("Métal uniquement", 13, "metal"),
    Modele("Cristal uniquement", 13, "cristal"),
    Modele("Deutérium uniquement", 13, "deuterium"),
)
LIVRAISONS = (
    Modele("Livraison précieuse", 11),
    Modele("Nébuleuse", 13),
    Modele("Livraisons perdues", 14),
)
COMBATS = (
    Modele("Petite rencontre alien", 12),
    Modele("Épave perdue", 13),
    Modele("Rencontre pirate moyenne", 14),
    Modele("Sauvetage", 15),
    Modele("Patrouille de chasseurs", 16, "flotte", 250),
    Modele("Rencontre alien", 18),
    Modele("Petite rencontre pirate", 18),
    Modele("Défense", 18),
    Modele("Vaisseau amiral alien", 20),
    Modele("Repaire pirate", 20),
    Modele("Marchand spécial", 20),
    Modele("Escadron de chasseurs", 20, "flotte", 600),
    Modele("Chaos", 25),
    Modele("Armada de chasseurs", 26, "flotte", 900),
)


def modeles_disponibles(genre, niveau):
    modeles = list(RESSOURCES_SEULES)
    if genre in (None, "delivery"):
        modeles.extend(LIVRAISONS)
    if genre in (None, "combat"):
        modeles.extend(m for m in COMBATS if niveau >= m.niveau_min)
    return modeles


def production_lithium(niveaux, economie):
    return sum(floor(15.36 * economie * n * 1.1 ** n) for n in niveaux)


@dataclass(frozen=True)
class Compte:
    scanners: tuple
    economie: int
    modules: dict
    poids: tuple
    general: bool
    renforcement: float

    @property
    def production(self):
        return production_lithium(self.scanners, self.economie)


def preparer_projection(compte, scan, niveau, mode, modeles, parts):
    """Précalcule chaque variante à une étoile et une vague, avant pondération."""
    total = sum(compte.scanners)
    if not 1 <= scan <= total or niveau < 1 or compte.economie <= 0:
        raise ValueError("Vérifie les niveaux et la vitesse économique.")
    if not modeles or any(niveau < m.niveau_min for m in modeles):
        raise ValueError("Variante indisponible à ce niveau.")
    if len(parts) != 4 or min(parts) < 0 or not np.isclose(sum(parts), 1):
        raise ValueError("La répartition doit totaliser 100 %.")
    multiplicateur = 2 if mode == "pvp" else 1
    if compte.general:
        multiplicateur += (2 if mode == "pvp" else .5) * (1 + compte.renforcement / 100)
    production = compte.production
    # Hypothèse de coût pour une collecte complète, hors partage avec des alliés.
    collecte = production * niveau / (4 * total)
    base = collecte * .0306 * compte.economie * multiplicateur
    conversion = (1 + .002 * np.array([compte.modules[k] for k in MODULES])) / TAUX
    # Les vaisseaux sont valorisés avec la composition d'un chasseur léger.
    valeur_flotte = .75 * (1 + .002 * compte.modules["4001"]) * (3 * compte.poids[0] + compte.poids[1]) / 4.5
    profils = dict(zip(("metal", "cristal", "deuterium", "flotte"), np.eye(4)))
    profils["mixte"] = parts
    budgets = np.array([base * m.coefficient for m in modeles])
    fractions = np.array([profils[m.profil] for m in modeles])
    ressources = budgets[:, None] * fractions[:, :3] * conversion
    flotte = budgets * fractions[:, 3] * valeur_flotte
    bruts = ressources @ compte.poids + flotte
    # Une borne par ressource, en lui attribuant tout le budget d'une offre mixte.
    possibles = np.array([np.ones(3) if m.profil == "mixte" else profils[m.profil][:3] for m in modeles])
    limites = (budgets[:, None] * possibles * conversion).max(axis=0)
    return {
        "scan": production * scan / (2 * total),
        "collecte": collecte,
        "ressources": ressources.mean(axis=0),
        "limites": limites,
        "vaisseaux": flotte.mean(),
        "brut": bruts.mean(),
        "meilleur": bruts.max(),
        "variante": modeles[bruts.argmax()].nom,
    }


def projeter_profil(preparation, vagues, etoiles):
    if not 1 <= vagues <= 10 or not 1 <= etoiles <= 5:
        raise ValueError("La simulation couvre 1 à 10 vagues et 1 à 5 étoiles.")
    facteur = etoiles * vagues * (vagues + 50) / 51
    return {
        **preparation,
        **{key: preparation[key] * facteur for key in ("ressources", "limites", "vaisseaux", "brut", "meilleur")},
        "collecte": preparation["collecte"] * etoiles * vagues,
    }
