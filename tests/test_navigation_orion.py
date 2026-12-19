import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from pages_streamlit.univers import Univers


class NavigationOrionTest(unittest.TestCase):
    def ouvrir(self, app, titre):
        menu = app.sidebar.get("component_instance")[0].proto
        options = json.loads(menu.json_args)["options"]
        choix = next(option for option in options if option.startswith(titre))
        # AppTest ne propose pas de clic direct sur le composant option_menu.
        etat = app._tree.get_widget_states()
        etat.widgets.add(id=menu.id, json_value=json.dumps(choix))
        app._run(etat)
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIn(titre, [element.value for element in app.main.title])

    def test_pages_depuis_le_menu(self):
        regles = {"speed": "8", "speedFleetPeaceful": "4",
                  "speedFleetWar": "2", "speedFleetHolding": "2"}
        with patch("pages_streamlit.univers.catalogue_univers", return_value=[Univers("Test", 1, "fr")]), \
                patch("pages_streamlit.univers.parametres_univers", return_value=regles):
            app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
            self.assertFalse(app.exception)
            for titre in ("Missions Orion", "Comparatif Orion"):
                with self.subTest(page=titre):
                    self.ouvrir(app, titre)
                    self.assertIn("Scanner", [champ.label for champ in app.main.number_input])

            self.ouvrir(app, "Missions Orion")
            self.assertFalse(app.toggle(key="orion_1fr_double_lithium").value)
            for bonus in ("ressources", "vaisseaux"):
                self.assertEqual(app.selectbox(key=f"orion_1fr_bonus_{bonus}").value, 0)
            app.number_input(key="orion_1fr_manuel_nombre").set_value(15)
            app.number_input(key="orion_1fr_manuel_totaux_Scanner").set_value(558)
            self.ouvrir(app, "Missions Orion")
            app.number_input(key="orion_1fr_anomalie_558").set_value(491)
            app.selectbox(key="orion_1fr_genre").select("Combat")
            app.selectbox(key="orion_1fr_bonus_ressources").select(25)
            app.selectbox(key="orion_1fr_bonus_vaisseaux").select(40)
            app.toggle(key="orion_1fr_double_lithium").set_value(True)
            self.ouvrir(app, "Missions Orion")
            net = next(m.value for m in app.metric if m.label == "Gain net · ressources")
            self.ouvrir(app, "Comparatif Orion")
            self.assertTrue(app.toggle(key="orion_1fr_double_lithium").value)
            self.assertEqual(app.selectbox(key="orion_1fr_bonus_ressources").value, 25)
            self.assertEqual(app.selectbox(key="orion_1fr_bonus_vaisseaux").value, 40)
            scenarios = next(df.value for df in app.dataframe if len(df.value) == 200)
            ligne = scenarios[(scenarios["Mission"] == "JcE · Combat") &
                              (scenarios["Étoiles"] == 3) & (scenarios["Vagues"] == 3)]
            self.assertEqual(ligne["Gain net"].item(), int("".join(net.split())))
