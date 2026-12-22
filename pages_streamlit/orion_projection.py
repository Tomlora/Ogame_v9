"""Simulation locale des offres Orion et de leur coût en lithium."""
from dataclasses import dataclass
from math import floor

import numpy as np


# Les taux choisis par le joueur ne servent qu'à valoriser les gains finaux.
TAUX = np.array([1., 1.5, 3.])
MODULES = ("4003", "4004", "4006")
PALIERS_BOOSTER = (0, *range(10, 41, 5))


@dataclass(frozen=True)
class Boosters:
    lithium_double: bool = False
    ressources: int = 0
    vaisseaux: int = 0

    def __post_init__(self):
        if self.ressources not in PALIERS_BOOSTER or self.vaisseaux not in PALIERS_BOOSTER:
            raise ValueError("Bonus attendu de 10 à 40 % par pas de 5, ou 0 sans objet.")

    @property
    def facteur_lithium(self):
        return 2 if self.lithium_double else 1

    def cout_unitaire(self, ratio_base):
        return ratio_base / self.facteur_lithium


@dataclass(frozen=True)
class Modele:
    nom: str
    coefficient: int
    profil: str = "mixte"
    niveau_min: int = 1


RESSOURCES_SEULES = (
    Modele("Livraison : métal", 13, "metal"),
    Modele("Livraison : cristal", 13, "cristal"),
    Modele("Livraison : deutérium", 13, "deuterium"),
)
LIVRAISONS = (
    Modele("Livraison précieuse", 11),
    Modele("Nébuleuse", 13),
    Modele("Livraisons perdues", 14),
)
COMBATS = (
    Modele("Rencontre mineure d’extraterrestres", 12),
    Modele("Rencontre intermédiaire d’extraterrestres", 13),
    Modele("Épave perdue", 13),
    Modele("Rencontre pirate intermédiaire", 14),
    Modele("Sauvetage", 15),
    Modele("Patrouille de chasseurs", 16, "flotte", 250),
    Modele("Rencontre d’extraterrestres", 18),
    Modele("Rencontre pirate mineure", 18),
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
    boosters: Boosters = Boosters()

    @property
    def production_base(self):
        return production_lithium(self.scanners, self.economie)

    @property
    def production(self):
        return self.production_base * self.boosters.facteur_lithium


def preparer_projection(compte, scan, niveau, mode, modeles, parts):
    """Prépare les facteurs des variantes communs à toutes les difficultés."""
    total = int(sum(compte.scanners))
    if not 1 <= scan <= total or niveau < 1 or compte.economie <= 0:
        raise ValueError("Vérifie les niveaux et la vitesse économique.")
    if not modeles or any(niveau < m.niveau_min for m in modeles):
        raise ValueError("Variante indisponible à ce niveau.")
    if len(parts) != 4 or min(parts) < 0 or not np.isclose(sum(parts), 1):
        raise ValueError("La répartition doit totaliser 100 %.")
    multiplicateur = 2 if mode == "pvp" else 1
    if compte.general:
        multiplicateur += (2 if mode == "pvp" else .5) * (1 + compte.renforcement / 100)
    # Le lithium gratuit augmente la capacité, sans renchérir le scan ou la collecte.
    production = compte.production_base
    bonus_milliemes = 2 * np.array([compte.modules[k] for k in MODULES]) + 10 * compte.boosters.ressources
    # Les vaisseaux sont valorisés avec la composition d'un chasseur léger.
    valeur_flotte = .75 * (1 + .002 * compte.modules["4001"]) * (3 * compte.poids[0] + compte.poids[1]) / 4.5
    valeur_flotte *= 1 + compte.boosters.vaisseaux / 100
    profils = dict(zip(("metal", "cristal", "deuterium", "flotte"), np.eye(4)))
    profils["mixte"] = parts
    fractions = np.array([profils[m.profil] for m in modeles])
    # Une borne par ressource, en lui attribuant tout le budget d'une offre mixte.
    possibles = np.array([np.ones(3) if m.profil == "mixte" else profils[m.profil][:3] for m in modeles])
    return {
        "scan": production * scan / (2 * total),
        "production_niveau": production * int(niveau),
        "total": total,
        "coefficients": np.array([m.coefficient for m in modeles], dtype=float) * compte.economie * multiplicateur,
        "milliemes": 1000 + bonus_milliemes,
        "fractions": fractions,
        "possibles": possibles,
        "mono": np.array([m.profil in ("metal", "cristal", "deuterium") for m in modeles]),
        "valeur_flotte": valeur_flotte,
        "poids": compte.poids,
        "modeles": modeles,
    }


def projeter_profil(preparation, vagues, etoiles):
    if not 1 <= vagues <= 10 or not 1 <= etoiles <= 5:
        raise ValueError("La simulation couvre 1 à 10 vagues et 1 à 5 étoiles.")
    # Arrondir le coût d'une vague au plus proche, les demi-unités vers le haut.
    total = preparation["total"]
    lithium = (preparation["production_niveau"] * etoiles + 2 * total) // (4 * total)
    # 0,0306 / 51 = 3 / 5000. Diviser en dernier évite de perdre une unité entière.
    numerateurs = preparation["coefficients"] * lithium * (vagues + 50) * 3
    montants = numerateurs[:, None] * preparation["milliemes"] / (5_000_000 * TAUX)
    # Hypothèse issue des gains observés sur les missions à ressource unique.
    # Les parts saisies pour une offre mixte portent sur la mission complète.
    mono = preparation["mono"]
    montants[mono] = np.floor(montants[mono])
    montants *= vagues
    fractions = preparation["fractions"]
    ressources = montants * fractions[:, :3]
    flotte = numerateurs / 5000 * vagues * fractions[:, 3] * preparation["valeur_flotte"]
    bruts = ressources @ preparation["poids"] + flotte
    return {
        "scan": preparation["scan"],
        "collecte": lithium * vagues,
        "ressources": ressources.mean(axis=0),
        "limites": (montants * preparation["possibles"]).max(axis=0),
        "vaisseaux": flotte.mean(),
        "brut": bruts.mean(),
        "meilleur": bruts.max(),
        "variante": preparation["modeles"][bruts.argmax()].nom,
    }
