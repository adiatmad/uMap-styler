"""Uses the screens the way a person does."""
import io
import json
import unittest
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def start():
    return AppTest.from_file(str(APP_PATH), default_timeout=30).run()


def texts(items):
    return " ".join(str(item.value) for item in items)


class ScreenTests(unittest.TestCase):
    def ok(self, app):
        self.assertEqual(len(app.exception), 0, texts(app.exception))
        return app

    def click(self, app, label):
        return self.ok(next(b for b in app.button if b.label == label).click().run())

    def test_starts_with_the_map_layer_and_every_screen_opens(self):
        app = self.ok(start())
        self.assertIn("Prepare a layer for uMap", texts(app.title))
        for screen in app.sidebar.radio[0].options:
            self.ok(app.sidebar.radio[0].set_value(screen).run())
        self.assertIn("Start here", texts(app.header))

    def test_example_gives_a_pop_up_and_an_empty_field_warning(self):
        app = self.click(self.ok(start()), "Try it with three example places")
        self.assertIn("3 places", texts(app.markdown))
        self.assertIn("**capacity:** 350", texts(app.markdown))
        self.assertIn("3 of 3 places have an empty field", texts(app.markdown))
        way = next(r for r in app.radio if r.label.startswith("How should uMap"))
        self.ok(way.set_value(way.options[1]).run())
        self.assertIn("{capacity}", texts(app.code))

    def test_warns_before_a_handwritten_description_is_replaced(self):
        app = self.click(self.ok(start()), "Try it with three example places")
        self.assertNotIn("replaces them", texts(app.warning))
        app.session_state.places[0]["properties"]["description"] = "Written by hand"
        self.ok(app.run())
        self.assertIn("description in 1 place. To keep", texts(app.warning))

    def test_list_from_excel_reports_what_did_not_match(self):
        app = self.click(self.ok(start()), "Try it with three example places")
        book = io.BytesIO()
        pd.DataFrame({"Name": ["example FIELD ", "Other place"], "water": ["Yes", "No"]}).to_excel(book, index=False)
        upload = next(u for u in app.file_uploader if u.label.startswith("List"))
        self.ok(upload.upload("list.xlsx", book.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet").run())
        self.click(app, "Add the list")
        self.assertIn("1 of 3 places found", texts(app.success))
        self.assertIn("Example school, Example road", texts(app.warning))
        self.assertIn("Other place", texts(app.warning))
        self.assertEqual(app.session_state.places[0]["properties"]["water"], "Yes")
        self.click(app, "Undo all changes")
        self.assertNotIn("water", app.session_state.places[0]["properties"])

    def test_a_new_column_stays_in_the_table(self):
        app = self.click(self.ok(start()), "Try it with three example places")
        self.ok(next(t for t in app.text_input if t.label == "Name of the new column").set_value("notes").run())
        self.click(app, "Add column")
        self.assertIn("notes", app.dataframe[0].value.columns if app.dataframe else [f for m in app.multiselect for f in m.options])

    def test_a_wrong_file_gives_a_message(self):
        app = self.ok(start())
        self.ok(app.file_uploader[0].upload("map.geojson", json.dumps({"hello": 1}).encode(), "application/json").run())
        self.assertTrue(app.error)


if __name__ == "__main__":
    unittest.main()
