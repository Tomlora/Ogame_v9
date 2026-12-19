import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from pages_streamlit.univers import Univers


class NavigationOrionTest(unittest.TestCase):
    def test_pages_depuis_le_menu(self):
        regles = {"speed": "8", "speedFleetPeaceful": "4",
                  "speedFleetWar": "2", "speedFleetHolding": "2"}
        with patch("pages_streamlit.univers.catalogue_univers", return_value=[Univers("Test", 1, "fr")]), \
                patch("pages_streamlit.univers.parametres_univers", return_value=regles):
            app = AppTest.from_file("cout_v9.py", default_timeout=30).run()
            self.assertFalse(app.exception)
            for titre in ("Missions Orion", "Comparatif Orion"):
                with self.subTest(page=titre):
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
                    self.assertIn("Scanner", [champ.label for champ in app.main.number_input])
