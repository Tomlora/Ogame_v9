import unittest
from dataclasses import replace

import numpy as np

from pages_streamlit.orion import bilan_mission, cadence_soutenable
from pages_streamlit.orion_projection import (
    Boosters, Compte, Modele, PALIERS_BOOSTER, modeles_disponibles, preparer_projection, projeter_profil,
)


class BoostersOrionTest(unittest.TestCase):
    compte = Compte((38,) * 3 + (37,) * 12, 10, {"4001": 10, "4003": 20, "4004": 30, "4006": 40},
                    (1, 1.5, 3), False, 0)

    def simuler(self, boosters, modeles=(Modele("Mixte", 14),)):
        compte = replace(self.compte, boosters=boosters)
        preparation = preparer_projection(compte, 558, 491, "pve", modeles, (.25, .25, .25, .25))
        return projeter_profil(preparation, 3, 3)

    def test_paliers_independants(self):
        self.assertEqual(PALIERS_BOOSTER, (0, 10, 15, 20, 25, 30, 35, 40))
        for invalide in (-5, 5, 12, 45):
            with self.assertRaises(ValueError):
                Boosters(ressources=invalide)
            with self.assertRaises(ValueError):
                Boosters(vaisseaux=invalide)
        base = self.simuler(Boosters())
        # 20, 30 et 40 niveaux spécialisés donnent respectivement 4, 6 et 8 %.
        facteurs_batiments = np.array([1.04, 1.06, 1.08])
        for res in PALIERS_BOOSTER:
            for flotte in PALIERS_BOOSTER:
                with self.subTest(res=res, flotte=flotte):
                    gain = self.simuler(Boosters(ressources=res, vaisseaux=flotte))
                    for cle in ("ressources", "limites"):
                        sans_batiments = base[cle] / facteurs_batiments
                        np.testing.assert_allclose(gain[cle], base[cle] + sans_batiments * res / 100)
                    self.assertAlmostEqual(gain["vaisseaux"], base["vaisseaux"] * (1 + flotte / 100))
                    self.assertAlmostEqual(gain["brut"], gain["ressources"] @ self.compte.poids + gain["vaisseaux"])
                    self.assertEqual(gain["collecte"], base["collecte"])
                    self.assertEqual(gain["scan"], base["scan"])

    def test_deuterium_seul_bonus_additif(self):
        modele = next(m for m in modeles_disponibles("combat", 600) if m.profil == "deuterium")

        def simuler(niveaux, bonus):
            compte = replace(self.compte, modules={**self.compte.modules, "4006": niveaux},
                             boosters=Boosters(ressources=bonus))
            preparation = preparer_projection(compte, 558, 600, "pvp", [modele], (1, 0, 0, 0))
            return projeter_profil(preparation, vagues=1, etoiles=2)

        base = simuler(0, 0)
        gain = simuler(200, 40)
        # 200 niveaux à 0,2 % et un objet à 40 % donnent un bonus total de 80 %.
        avant_bonus = base["collecte"] * .0306 * self.compte.economie * 2 * 13 / 3
        self.assertEqual(base["ressources"][2], int(avant_bonus))
        self.assertEqual(gain["ressources"][2], int(avant_bonus * 1.8))
        np.testing.assert_array_equal(gain["ressources"], gain["limites"])

    def test_arrondi_collecte_par_vague(self):
        compte = replace(self.compte, scanners=(40,) * 16)
        for niveau, etoiles, vagues, attendu in (
            (670, 5, 3, 17_466_399),  # 5 822 132,5 arrondi à 5 822 133 par vague
            (718, 2, 5, 12_478_480),
            (754, 4, 4, 20_966_628),
        ):
            with self.subTest(niveau=niveau):
                modeles = modeles_disponibles("delivery", niveau)
                prep = preparer_projection(compte, 640, niveau, "pve", modeles, (1, 0, 0, 0))
                self.assertEqual(projeter_profil(prep, vagues, etoiles)["collecte"], attendu)

    def test_cristal_par_vague_et_moyenne_des_variantes(self):
        compte = replace(self.compte, scanners=(40,) * 16, modules={**self.compte.modules, "4004": 193})
        modeles = modeles_disponibles("delivery", 640)

        def simuler(selection):
            prep = preparer_projection(compte, 640, 640, "pvp", selection, (.25, .25, .25, .25))
            return projeter_profil(prep, vagues=3, etoiles=4)

        detail = [simuler([m]) for m in modeles]
        cristal = next(g for m, g in zip(modeles, detail) if m.profil == "cristal")
        self.assertEqual(cristal["ressources"][1], 101_969_649)
        ensemble = simuler(modeles)
        self.assertAlmostEqual(ensemble["brut"], np.mean([g["brut"] for g in detail]))
        self.assertEqual(ensemble["meilleur"], max(g["brut"] for g in detail))
        np.testing.assert_array_equal(ensemble["limites"], np.max([g["limites"] for g in detail], axis=0))

    def test_rencontre_intermediaire_repartition_variable(self):
        rencontres = {m.nom: m for m in modeles_disponibles("combat", 853) if "d’extraterrestres" in m.nom}
        self.assertEqual({nom: m.coefficient for nom, m in rencontres.items()}, {
            "Rencontre mineure d’extraterrestres": 12,
            "Rencontre intermédiaire d’extraterrestres": 13,
            "Rencontre d’extraterrestres": 18,
        })
        modele = rencontres["Rencontre intermédiaire d’extraterrestres"]
        self.assertNotIn(modele, modeles_disponibles("delivery", 853))
        compte = replace(self.compte, boosters=Boosters(ressources=40))
        parts = (.300, .466, .234, 0)
        profil = preparer_projection(compte, 558, 853, "pve", [modele], parts)
        gain = projeter_profil(profil, vagues=5, etoiles=5)
        np.testing.assert_allclose(gain["ressources"] / gain["limites"], parts[:3])
        budget = gain["collecte"] * .0306 * compte.economie * 55 / 51 * 13
        avant_bonus = gain["ressources"] / np.array([1.44, 1.46, 1.48])
        self.assertAlmostEqual(avant_bonus @ compte.poids / budget, 1)

    def test_meilleure_variante_apres_bonus(self):
        modeles = (Modele("Métal", 13, "metal"), Modele("Flotte", 16, "flotte"))
        base = self.simuler(Boosters(), modeles)
        gain = self.simuler(Boosters(vaisseaux=40), modeles)
        self.assertEqual(base["variante"], "Métal")
        self.assertEqual(gain["variante"], "Flotte")
        self.assertAlmostEqual(gain["meilleur"], gain["vaisseaux"] * 2)
        np.testing.assert_array_equal(gain["limites"], base["limites"])

    def test_lithium_double_sans_surcout(self):
        objet = Boosters(lithium_double=True)
        compte = replace(self.compte, boosters=objet)
        self.assertEqual(compte.production, self.compte.production * 2)
        base = self.simuler(Boosters())
        double = self.simuler(objet)
        for cle in ("scan", "collecte", "brut", "meilleur", "vaisseaux", "ressources", "limites"):
            np.testing.assert_array_equal(double[cle], base[cle])
        lithium, net = bilan_mission(base, 2, 3, 700)
        besoin, net_double = bilan_mission(double, 2, objet.cout_unitaire(3), 700)
        self.assertEqual(besoin, lithium)
        self.assertAlmostEqual(net_double, net + lithium * 1.5)
        cadence = cadence_soutenable(100, self.compte.production, lithium)
        self.assertEqual(cadence_soutenable(100, compte.production, lithium), 2 * cadence)
        self.assertEqual(cadence_soutenable(1, compte.production, lithium), 1)
