"""Coûts par niveau et financement de plusieurs objectifs avec du métal."""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from typing import NamedTuple


AM_PAR_LOOTBOX = 60_000


class Ressources(NamedTuple):
    metal: int
    cristal: int
    deuterium: int

    def manquantes(self, stocks):
        return Ressources(*(max(0, cout - stock) for cout, stock in zip(self, stocks)))


@dataclass(frozen=True)
class Technologie:
    code: str
    base: tuple
    facteur: float = 2
    forme_de_vie: str = ""

    def cout_niveau(self, niveau, reduction=0):
        # Le classeur cost_v9.xlsx multiplie aussi par le niveau pour les FdV.
        facteur = Fraction(str(self.facteur)) ** (niveau - 1)
        if self.forme_de_vie:
            facteur *= niveau
        part = 1 - Fraction(str(reduction)) / 100

        def prix(base):
            brut = base * facteur
            # L'astrophysique s'arrondit à la centaine la plus proche.
            entier = (brut + 50) // 100 * 100 if self.code == "124" else int(brut)
            return int(entier * part)

        return Ressources(*(prix(base) for base in self.base))


# Identifiant OGLight, coûts du premier niveau (M, C, D) et facteur si différent de 2.
# https://board.fr.ogame.gameforge.com/index.php?thread/710820-options-formules/
BATIMENTS = {
    "Mine de métal": Technologie("1", (60, 15, 0), 1.5),
    "Mine de cristal": Technologie("2", (48, 24, 0), 1.6),
    "Synthétiseur de deutérium": Technologie("3", (225, 75, 0), 1.5),
    "Centrale électrique solaire": Technologie("4", (75, 30, 0), 1.5),
    "Centrale électrique de fusion": Technologie("12", (900, 360, 180), 1.8),
    "Hangar de métal": Technologie("22", (1_000, 0, 0)),
    "Hangar de cristal": Technologie("23", (1_000, 500, 0)),
    "Réservoir de deutérium": Technologie("24", (1_000, 1_000, 0)),
    "Usine de robots": Technologie("14", (400, 120, 200)),
    "Usine de nanites": Technologie("15", (1_000_000, 500_000, 100_000)),
    "Chantier spatial": Technologie("21", (400, 200, 100)),
    "Laboratoire de recherche": Technologie("31", (200, 400, 200)),
    "Terraformeur": Technologie("33", (0, 50_000, 100_000)),
    "Dépôt de ravitaillement": Technologie("34", (20_000, 40_000, 0)),
    "Dock spatial": Technologie("36", (200, 0, 50), 5),
    "Silo de missiles": Technologie("44", (20_000, 20_000, 1_000)),
    "Base lunaire": Technologie("41", (20_000, 40_000, 20_000)),
    "Phalange de capteur": Technologie("42", (20_000, 40_000, 20_000)),
    "Porte de saut spatial": Technologie("43", (2_000_000, 4_000_000, 2_000_000)),
}

RECHERCHES = {
    "Astrophysique": Technologie("124", (4_000, 8_000, 4_000), 1.75),
    "Technologie Énergie": Technologie("113", (0, 800, 400)),
    "Technologie Laser": Technologie("120", (200, 100, 0)),
    "Technologie à ions": Technologie("121", (1_000, 300, 100)),
    "Technologie Hyperespace": Technologie("114", (0, 4_000, 2_000)),
    "Technologie Plasma": Technologie("122", (2_000, 4_000, 1_000)),
    "Réacteur à combustion": Technologie("115", (400, 0, 600)),
    "Réacteur à impulsion": Technologie("117", (2_000, 4_000, 600)),
    "Propulsion hyperespace": Technologie("118", (10_000, 20_000, 6_000)),
    "Technologie Espionnage": Technologie("106", (200, 1_000, 200)),
    "Technologie Ordinateur": Technologie("108", (0, 400, 600)),
    "Réseau de recherche intergalactique": Technologie("123", (240_000, 400_000, 160_000)),
    "Technologie Graviton": Technologie("199", (0, 0, 0), 3),
    "Technologie Armes": Technologie("109", (800, 200, 0)),
    "Technologie Bouclier": Technologie("110", (200, 600, 0)),
    "Technologie Protection des vaisseaux spatiaux": Technologie("111", (1_000, 0, 0)),
}


def catalogue(data, orion):
    batiments = dict(BATIMENTS)
    for code, (nom, base) in orion.items():
        batiments[nom] = Technologie(code, base, 1.5)

    # La Forge runique figure dans cost_v9.xlsx mais manque dans data_cost.xlsx.
    batiments_fdv = {"Forge runique": Technologie("", (5_000, 3_800, 1_000), 1.7, "Rocas")}
    recherches_fdv = {}
    colonnes = ["Type", "Lifeform", "Name FR", "metal base cost", "crystal base cost",
                "deut base cost", "metal increase factor"]
    for genre, race, nom, m, c, d, facteur in data[colonnes].itertuples(index=False, name=None):
        groupe = batiments_fdv if genre == "Building" else recherches_fdv
        groupe[nom.strip()] = Technologie("", (m, c, d), facteur, race)
    return {"Bâtiment": batiments, "Recherche": RECHERCHES,
            "Bâtiment FdV": batiments_fdv, "Recherche FdV": recherches_fdv}


def cumul(couts):
    metal = cristal = deuterium = 0
    for m, c, d in couts:
        metal += m
        cristal += c
        deuterium += d
    return Ressources(metal, cristal, deuterium)


def cout_objectif(techno, actuel, cible, quantite=1, reduction=0):
    if not 0 <= actuel < cible:
        raise ValueError("Le niveau visé doit dépasser le niveau actuel.")
    if quantite < 1 or not 0 <= reduction <= 100:
        raise ValueError("Vérifie la quantité et la réduction.")
    unitaire = cumul(techno.cout_niveau(n, reduction) for n in range(actuel + 1, cible + 1))
    return Ressources(*(montant * quantite for montant in unitaire))


@dataclass(frozen=True)
class Budget:
    a_garder: int
    pour_cristal: int
    pour_deuterium: int
    par_lootbox: int
    stock_metal: int = 0

    @property
    def metal(self):
        return self.a_garder + self.pour_cristal + self.pour_deuterium

    @property
    def metal_manquant(self):
        return max(0, self.metal - self.stock_metal)

    @property
    def nombre(self):
        return (self.metal_manquant + self.par_lootbox - 1) // self.par_lootbox

    @property
    def antimatiere(self):
        return self.nombre * AM_PAR_LOOTBOX

    @property
    def reste(self):
        return self.stock_metal + self.nombre * self.par_lootbox - self.metal


def budget(cout, par_lootbox, taux_cristal, taux_deuterium, stocks=Ressources(0, 0, 0)):
    if par_lootbox <= 0 or taux_cristal <= 0 or taux_deuterium <= 0:
        raise ValueError("Le contenu de la lootbox et les taux doivent être positifs.")
    if min(stocks) < 0:
        raise ValueError("Les stocks ne peuvent pas être négatifs.")
    # Seuls les manques en cristal et deutérium sont échangés. Le métal en stock
    # couvre à la fois le métal à garder et les deux échanges, avant tout achat.
    manque = cout.manquantes(stocks)
    return Budget(cout.metal,
                  ceil(3 * manque.cristal / Fraction(str(taux_cristal))),
                  ceil(3 * manque.deuterium / Fraction(str(taux_deuterium))),
                  par_lootbox, stocks.metal)
