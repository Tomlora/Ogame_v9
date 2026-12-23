import json
import unittest
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from pages_streamlit.lootbox import niveaux_oglight
from pages_streamlit.lootbox_calcul import (
    BATIMENTS, RECHERCHES, Ressources, budget, catalogue, cout_objectif, cumul,
)
from pages_streamlit.orion import BUILDINGS


class CalculLootboxTest(unittest.TestCase):
    def test_niveau_unique_repete_et_serie(self):
        mine = BATIMENTS["Mine de métal"]
        self.assertEqual(cout_objectif(mine, 46, 47, 16), (120_911_928_928, 30_227_982_224, 0))
        self.assertEqual(cout_objectif(mine, 47, 50), (53_843_593_350, 13_460_898_337, 0))
        self.assertEqual(cout_objectif(mine, 0, 3, 2), (570, 140, 0))
        with self.assertRaises(ValueError):
            cout_objectif(mine, 47, 47)

    def test_recherches_et_arrondi_astrophysique(self):
        astro = RECHERCHES["Astrophysique"]
        self.assertEqual(cout_objectif(astro, 2, 3), (12_300, 24_500, 12_300))
        self.assertEqual(cout_objectif(astro, 4, 5), (37_500, 75_000, 37_500))
        self.assertEqual(cout_objectif(RECHERCHES["Technologie Plasma"], 0, 2), (6_000, 12_000, 3_000))
        graviton = cout_objectif(RECHERCHES["Technologie Graviton"], 0, 1)
        self.assertEqual(budget(graviton, 100, 2, 1).nombre, 0)

    def test_catalogue_et_couts_fdv_en_unites(self):
        groupes = catalogue(pd.read_excel("data_cost.xlsx"), BUILDINGS)
        for race in ("Humain", "Rocas", "Méca", "Kaelesh"):
            for groupe, nombre in (("Bâtiment FdV", 12), ("Recherche FdV", 18)):
                self.assertEqual(sum(t.forme_de_vie == race for t in groupes[groupe].values()), nombre)
        batiments = groupes["Bâtiment FdV"]
        self.assertEqual(cout_objectif(batiments["Secteur résidentiel"], 0, 2), (23, 6, 0))
        self.assertEqual(cout_objectif(batiments["Forge runique"], 1, 2), (17_000, 12_920, 3_400))
        tech = groupes["Recherche FdV"]["Ambassadeurs intergalactiques"]
        self.assertEqual(cout_objectif(tech, 1, 2, 2, 10), (23_400, 11_700, 2_340))
        self.assertEqual(cout_objectif(groupes["Bâtiment"]["Scanner"], 1, 2), (135, 67, 22))

    def test_echanges_sur_le_cumul_et_achat_au_superieur(self):
        cout = cumul([Ressources(2, 1, 0), Ressources(5, 1, 1)])
        exact = budget(cout, 13, 2, 1)
        self.assertEqual((exact.a_garder, exact.pour_cristal, exact.pour_deuterium), (7, 3, 3))
        self.assertEqual((exact.nombre, exact.reste, exact.antimatiere), (1, 0, 60_000))
        moyen = budget(cout, 13, 1.79, 0.89)
        self.assertEqual((moyen.pour_cristal, moyen.pour_deuterium), (4, 4))
        self.assertEqual((moyen.nombre, moyen.reste, moyen.antimatiere), (2, 11, 120_000))

    def test_precision_et_taux_invalides(self):
        grand = 10 ** 18
        plan = budget(Ressources(1, 179 * grand, 89 * grand), 600 * grand, 1.79, 0.89)
        self.assertEqual(plan.metal, 600 * grand + 1)
        self.assertEqual(plan.nombre, 2)
        for params in ((0, 2, 1), (100, 0, 1), (100, 2, -1)):
            with self.assertRaises(ValueError):
                budget(Ressources(1, 2, 3), *params)

    def test_stocks_deduits_une_fois_avant_les_echanges(self):
        cout = cumul([Ressources(60, 15, 0), Ressources(40, 15, 10)])
        plan = budget(cout, 10, 2, 1, stocks=Ressources(110, 27, 8))
        # Les échanges coûtent 5 et 6 unités de métal. Il en reste 10 en stock
        # après avoir réservé les 100 unités destinées aux objectifs.
        self.assertEqual((plan.pour_cristal, plan.pour_deuterium), (5, 6))
        self.assertEqual(plan.metal_manquant, 1)
        self.assertEqual((plan.nombre, plan.antimatiere, plan.reste), (1, 60_000, 9))
        exact = budget(cout, 10, 2, 1, stocks=Ressources(111, 27, 8))
        self.assertEqual((exact.nombre, exact.antimatiere, exact.reste), (0, 0, 0))

    def test_surplus_conserves_et_stock_invalide(self):
        cout = Ressources(100, 25, 30)
        plan = budget(cout, 10, 2, 1, stocks=Ressources(120, 26, 40))
        self.assertEqual((plan.nombre, plan.reste), (0, 20))
        plan = budget(cout, 10, 2, 1, stocks=Ressources(90, 1_000, 1_000))
        self.assertEqual((plan.nombre, plan.pour_cristal, plan.pour_deuterium), (1, 0, 0))
        with self.assertRaises(ValueError):
            budget(cout, 10, 2, 1, stocks=Ressources(0, -1, 0))

    def test_oglight_astres_incomplets_et_recherche_commune(self):
        export = {"myPlanets": {
            "a": {"type": "planet", "1": 47, "124": 25},
            "b": {"type": "planet", "124": 24},
            "c": {"type": "moon", "1": 0, "41": 9, "124": 25},
        }}
        self.assertEqual(niveaux_oglight(export, "1", False), ({47: 1}, 1))
        self.assertEqual(niveaux_oglight(export, "41", False), ({9: 1}, 0))
        self.assertEqual(niveaux_oglight(export, "124", True), ({25: 1}, 0))
        for invalide in ({}, [], {"myPlanets": {"a": {"type": "planet", "1": True}}}):
            with self.assertRaises(ValueError):
                niveaux_oglight(invalide, "1", False)


class OngletLootboxTest(unittest.TestCase):
    def ouvrir(self, app, page="Lootbox"):
        menu = app.sidebar.get("component_instance")[0].proto
        self.assertIn(page, json.loads(menu.json_args)["options"])
        etat = app._tree.get_widget_states()
        etat.widgets.add(id=menu.id, json_value=json.dumps(page))
        app._run(etat)
        self.assertFalse(app.exception)
        return {m.label: " ".join(m.value.split()) for m in app.metric}

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_avertissement_en_bas_de_page_avec_et_sans_estimation(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        app.selectbox(key="loot_0_nom_Bâtiment").select("Scanner")
        app.number_input(key="loot_0_cible").set_value(2)
        for saisie in ("", "0", "100"):
            with self.subTest(metal=saisie):
                app.text_input(key="loot_metal").set_value(saisie)
                mesures = self.ouvrir(app)
                self.assertEqual(bool(mesures), saisie == "100")
                self.assertFalse(any("classeur" in texte.value for texte in app.main.caption))
                dernier = list(app.main.children.values())[-1]
                self.assertEqual(dernier.type, "warning")
                self.assertIn("à titre indicatif", dernier.value)
                self.assertIn("vérifier toi-même", dernier.value)

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_budget_sous_les_objectifs_avant_les_ressources(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        app.text_input(key="loot_metal").set_value("100\u00a0000\u00a0000")
        app.selectbox(key="loot_0_groupe").select("Recherche")
        app.number_input(key="loot_0_actuel").set_value(29)
        app.number_input(key="loot_0_cible").set_value(31)
        mesures = self.ouvrir(app)
        self.assertEqual(list(mesures.items())[:2], [
            ("Lootboxes de métal à acheter", "9 491"),
            ("Coût total des lootboxes", "569 460 000 AM"),
        ])
        ordre = [element.type for element in app.main]
        self.assertLess(max(i for i, t in enumerate(ordre) if t == "number_input"), ordre.index("metric"))
        self.assertLess(ordre.index("metric"), ordre.index("dataframe"))
        detail = next(e for e in app.expander if e.label == "Détail par objectif").dataframe[0].value.iloc[0]
        self.assertEqual(detail["Objectif"], "Astrophysique")
        self.assertEqual(detail["Niveaux à acheter"], "30 à 31")
        self.assertEqual(" ".join(detail["Métal"].split()), "122 884 214 300")
        self.assertEqual(" ".join(detail["Cristal"].split()), "245 768 428 600")
        self.assertEqual(" ".join(detail["Deutérium"].split()), "122 884 214 300")

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_stocks_saisie_persistance_et_remise_a_zero(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        self.assertEqual([champ.label for champ in app.text_input if champ.key.startswith("loot_stock_")],
                         ["Métal", "Cristal", "Deutérium"])
        app.text_input(key="loot_metal").set_value("1000")
        app.selectbox(key="loot_0_groupe").select("Recherche")
        app.number_input(key="loot_0_cible").set_value(1)
        app.number_input(key="loot_cristal").set_value(2.0)
        app.number_input(key="loot_deut").set_value(1.0)
        sans_stocks = self.ouvrir(app)
        self.assertEqual(sans_stocks["Lootboxes de métal à acheter"], "28")
        app.text_input(key="loot_stock_metal").set_value("5 000")
        app.text_input(key="loot_stock_cristal").set_value("6.000")
        app.text_input(key="loot_stock_deuterium").set_value("3\u00a0000")
        mesures = self.ouvrir(app)
        self.assertEqual(mesures["Lootboxes de métal à acheter"], "5")
        self.assertEqual(mesures["Coût total des lootboxes"], "300 000 AM")
        manque = app.dataframe[0].value["À compléter"]
        self.assertEqual([" ".join(v.split()) for v in manque], ["0", "2 000", "1 000"])
        self.ouvrir(app, "Fusion 2026")
        self.assertEqual(self.ouvrir(app), mesures)
        app.text_input(key="loot_stock_metal").set_value("-1")
        self.assertFalse(self.ouvrir(app))
        self.assertTrue(app.error)
        app.text_input(key="loot_stock_metal").set_value("11 000")
        self.assertEqual(self.ouvrir(app)["Coût total des lootboxes"], "0 AM")
        app.button(key="loot_vider_stocks").click()
        self.assertEqual(self.ouvrir(app), sans_stocks)

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_menu_cumul_modification_et_suppression(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        self.assertFalse(app.error)
        app.text_input(key="loot_metal").set_value("1.000.000.000")
        app.number_input(key="loot_0_cible").set_value(47)
        app.number_input(key="loot_0_quantite").set_value(16)
        mesures = self.ouvrir(app)
        self.assertEqual(mesures["Lootboxes de métal à acheter"], "172")
        self.assertEqual(mesures["Coût total des lootboxes"], "10 320 000 AM")
        app.button(key="loot_ajouter").click()
        self.assertFalse(self.ouvrir(app))
        app.selectbox(key="loot_1_groupe").select("Recherche")
        app.number_input(key="loot_1_cible").set_value(1)
        app.number_input(key="loot_cristal").set_value(2.0)
        app.number_input(key="loot_deut").set_value(1.0)
        self.assertEqual(self.ouvrir(app)["Métal nécessaire"], "166 253 930 264")
        app.button(key="loot_0_supprimer").click()
        self.assertEqual(self.ouvrir(app)["Métal nécessaire"], "28 000")
        app.number_input(key="loot_1_actuel").set_value(2)
        self.assertFalse(self.ouvrir(app))
        self.assertTrue(app.error)

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_objectifs_fdv_et_saisie_metal(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        app.selectbox(key="loot_0_groupe").select("Bâtiment FdV")
        app.number_input(key="loot_0_actuel").set_value(0)
        app.number_input(key="loot_0_cible").set_value(2)
        app.button(key="loot_ajouter").click()
        self.ouvrir(app)
        app.selectbox(key="loot_1_groupe").select("Recherche FdV")
        app.number_input(key="loot_1_cible").set_value(1)
        for saisie in ("0", "1.25", "-100"):
            app.text_input(key="loot_metal").set_value(saisie)
            self.assertFalse(self.ouvrir(app))
            self.assertTrue(app.error)
        app.text_input(key="loot_metal").set_value("10 000")
        app.number_input(key="loot_cristal").set_value(2.0)
        app.number_input(key="loot_deut").set_value(1.0)
        mesures = self.ouvrir(app)
        self.assertEqual(mesures["Métal nécessaire"], "10 282")
        self.assertEqual(mesures["Lootboxes de métal à acheter"], "2")
        self.ouvrir(app, "Fusion 2026")
        self.assertEqual(self.ouvrir(app), mesures)

    @patch("pages_streamlit.univers.catalogue_univers", side_effect=OSError("hors ligne"))
    def test_import_oglight_et_modification_des_objectifs(self, _):
        app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
        self.ouvrir(app)
        export = {"myPlanets": {str(i): {"type": "planet", "1": n}
                                for i, n in enumerate((45, 46, 46, 47, 50))}}
        app.file_uploader[0].upload("test.json", json.dumps(export).encode(), "application/json")
        app.text_input(key="loot_metal").set_value("1 000 000 000")
        self.ouvrir(app)
        app.number_input(key="loot_import_cible").set_value(47)
        self.ouvrir(app)
        app.button(key="loot_import_ajouter").click()
        self.assertEqual(self.ouvrir(app)["Lootboxes de métal à acheter"], "40")
        self.assertEqual([n.value for n in app.number_input if n.label == "Niveau actuel"], [45, 46])
        self.assertEqual([n.value for n in app.number_input if n.label == "Quantité"], [1, 2])
        app.selectbox(key="loot_2_groupe").select("Bâtiment FdV")
        self.ouvrir(app)
        app.selectbox(key="loot_2_race").select("Rocas")
        self.ouvrir(app)
        self.assertIn("Monument rocheux", app.selectbox(key="loot_2_nom_Bâtiment FdV").options)
