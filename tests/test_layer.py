"""Made-up places like the ones on an evacuation map. No real data."""
import copy
import json
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import layer as L

STYLE = {"color": "#FFD600", "iconClass": "Drop"}


def place(name, **more):
    return {"type": "Feature", "id": name.lower(), "geometry": {"type": "Point", "coordinates": [115.59, -8.27]}, "properties": {"name": name, **more}}


PLACES = [
    place("Titik Kumpul 1", kapasitas=350, aktif=True, kontak=None, catatan="N/A", hp="0812", _umap_options=STYLE),
    place("Titik Kumpul 2", kapasitas=80.5, aktif=False),
    {**place("Jalur Evakuasi"), "geometry": {"type": "LineString", "coordinates": [[115.5, -8.2, 10], [115.6, -8.3, 12]]}},
]
file_of = lambda features: json.dumps({"type": "FeatureCollection", "features": features}).encode()


class RoundTrip(unittest.TestCase):
    def test_nothing_touched_is_nothing_changed(self):
        features = L.read_layer("a.geojson", file_of(PLACES))
        same, changed = L.apply_table(features, L.to_table(features))
        self.assertEqual((same, changed), (PLACES, 0))
        back = L.table_from_excel("a.xlsx", L.excel_of(features))
        self.assertEqual(L.apply_table(features, back), (PLACES, 0))
        self.assertEqual(json.loads(L.geojson_of(same))["features"], PLACES)

    def test_only_the_edited_value_changes_and_numbers_stay_numbers(self):
        table = L.to_table(PLACES)
        table.loc[1, "kapasitas"], table.loc[2, "aktif"], table.loc[3, "name"] = "400", "true", "Jalur utama 5 m"
        table["baru"] = ["", "ya", None]
        out, changed = L.apply_table(PLACES, table)
        self.assertEqual(changed, 4)
        self.assertEqual(out[0]["properties"], {**PLACES[0]["properties"], "kapasitas": 400})
        self.assertEqual(out[1]["properties"], {**PLACES[1]["properties"], "aktif": True, "baru": "ya"})
        self.assertEqual(out[2]["properties"], {"name": "Jalur utama 5 m"})

    def test_an_emptied_cell_removes_the_value(self):
        table = L.to_table(PLACES)
        table.loc[1, "hp"] = ""
        self.assertNotIn("hp", L.apply_table(PLACES, table)[0][0]["properties"])

    def test_excel_may_be_sorted_and_shortened(self):
        table = L.to_table(PLACES).iloc[[2, 0]]
        table.loc[1, "name"] = "Lapangan"
        out, changed = L.apply_table(PLACES, table)
        self.assertEqual((changed, [f["properties"]["name"] for f in out]), (1, ["Lapangan", "Titik Kumpul 2", "Jalur Evakuasi"]))

    def test_excel_changes_no_text_by_itself(self):
        for text in ("=1+1", "=SUM(A1)", "line\r\nline", "line\rline", "pasted\x0bfrom Word", " spaces ", "007"):
            features = [place("A", note=text)]
            back, changed = L.apply_table(features, L.table_from_excel("a.xlsx", L.excel_of(features)))
            self.assertEqual((back, changed), (features, 0), repr(text))

    def test_a_place_without_values_stays_as_it_was(self):
        features = [{"type": "Feature", "geometry": None, "properties": None}, place("A")]
        self.assertEqual(L.apply_table(features, L.to_table(features)), (features, 0))

    def test_excel_without_the_row_numbers_is_refused(self):
        with self.assertRaisesRegex(ValueError, "_row is missing"):
            L.table_from_excel("a.csv", b"name\nx\n")
        with self.assertRaisesRegex(ValueError, "repeated"):
            L.table_from_excel("a.csv", b"_row,name\n1,x\n1,y\n")


class Reading(unittest.TestCase):
    def test_a_comma_inside_a_heading_does_not_separate_columns(self):
        for header, columns in (('"Name, address, phone";age', ["Name, address, phone", "age"]), ('"a;b;c",d', ["a;b;c", "d"]), ('"two\nlines",b;c,d', ["two\nlines", "b;c", "d"]), ("one", ["one"])):
            self.assertEqual(list(L.read_table("a.csv", (header + "\n").encode())), columns)

    def test_excel_leaves_the_commas_of_a_heading_without_quotes(self):
        table = L.read_table("a.csv", "Name, address, phone, note;age\nAna;1,5\nBeto;2\n".encode())
        self.assertEqual(list(table["age"]), ["1,5", "2"])

    def test_a_group_of_shapes_has_a_place(self):
        group = {"type": "GeometryCollection", "geometries": [{"type": "Point", "coordinates": [115.5, -8.2]}]}
        self.assertEqual(L.without_place([{"type": "Feature", "geometry": group, "properties": {}}, {"type": "Feature", "geometry": None, "properties": {}}]), [2])

    def test_table_with_coordinates(self):
        features = L.read_layer("a.csv", "nama;Latitude;Longitude;hp\nPura;-8,27;115,59;0812\nX;;;\n".encode("utf-8-sig"))
        self.assertEqual(features[0]["geometry"]["coordinates"], [115.59, -8.27])
        self.assertEqual(features[0]["properties"], {"nama": "Pura", "hp": "0812"})
        self.assertEqual(L.without_place(features), [2])

    def test_whole_umap_backup_and_wrong_files(self):
        backup = json.dumps({"type": "umap", "layers": [{"features": PLACES[:1]}, {"features": PLACES[1:]}]}).encode()
        self.assertEqual(L.read_layer("a.umap", backup), PLACES)
        for name, data in (("a.geojson", b"hello"), ("a.geojson", b"[1]"), ("a.csv", b"name\nx\n")):
            with self.assertRaises(ValueError):
                L.read_layer(name, data)

    def test_combine_keeps_every_place_and_no_id_twice(self):
        out = L.combine([PLACES, PLACES[:1]])
        ids = [f.get("id") for f in out]
        self.assertEqual((len(out), ids), (4, ["titik kumpul 1", "titik kumpul 2", "jalur evakuasi", None]))


class Join(unittest.TestCase):
    def test_never_adds_a_place_and_reports_the_rest(self):
        table = pd.DataFrame({"Nama": [" titik  kumpul 1", "Titik Kumpul 1", "Banjar"], "kapasitas": ["999", "1", "5"], "penjaga": ["Ana Test", "Beto Test", "X"]})
        before = copy.deepcopy(PLACES)
        out, report = L.join(PLACES, table, "name", "Nama")
        self.assertEqual(len(out), 3)
        self.assertEqual((out[0]["properties"]["kapasitas"], out[0]["properties"]["penjaga"]), (350, "Ana Test"))
        self.assertEqual(report, {"matched": 1, "missing": ["Titik Kumpul 2", "Jalur Evakuasi"], "twice": ["Titik Kumpul 1"], "unused": ["Banjar"], "kept": 1})
        self.assertEqual(L.join(PLACES, table, "name", "Nama", replace=True)[0][0]["properties"]["kapasitas"], 999)
        self.assertEqual(PLACES, before, "the input stays as it is")


class PopUp(unittest.TestCase):
    def test_template(self):
        self.assertEqual(L.template("name", ["kapasitas", "hp"], "foto", {"hp": "Telepon"}), "# {name}\n{{{foto}}}\n**kapasitas:** {kapasitas}\n**Telepon:** {hp}")

    def test_description_leaves_empty_fields_out(self):
        out = L.write_descriptions(PLACES, "name", ["kapasitas", "kontak", "hp"], "foto")
        self.assertEqual([f["properties"]["description"] for f in out], ["**kapasitas:** 350\n**hp:** 0812", "**kapasitas:** 80.5", ""])
        self.assertEqual(out[0]["properties"]["_umap_options"], STYLE)

    def test_counts_the_texts_that_the_pop_up_replaces(self):
        features = [place("A", description="Written by hand", code="T1"), place("B", code="T2"), place("C", description="", code="C")]
        self.assertEqual(L.replaced(features, L.write_descriptions(features, "name", ["code"])), {"description": 1})
        self.assertEqual(L.replaced(features, L.write_descriptions(features, "code", ["code"])), {"name": 2, "description": 1})
        kept = L.write_descriptions(features, "name", ["description", "code"])
        self.assertIn("Written by hand", kept[0]["properties"]["description"])

    def test_names_that_umap_cannot_read(self):
        features = [place("A", **{"no-hp": "1", "no hp": "2", "Nama.PO": "3"})]
        out, names = L.rename_unusable(features, ["no-hp", "Nama.PO", "name"])
        self.assertEqual(names, {"no-hp": "no hp 2", "Nama.PO": "Nama PO"})
        self.assertEqual(out[0]["properties"], {"name": "A", "no hp 2": "1", "no hp": "2", "Nama PO": "3"})

    def test_pipes_become_columns_without_changing_words(self):
        features = [place("A", info="Jalur: Jalur utama 5 m | Kontak: help desk | jam: 08:00")]
        self.assertEqual(L.pipe_columns(features), ["info"])
        properties = L.split_pipes(features, "info")[0]["properties"]
        self.assertEqual((properties["Jalur"], properties["Kontak"], properties["jam"]), ("Jalur utama 5 m", "help desk", "08:00"))


class FullBackupTests(unittest.TestCase):
    BACKUP = json.dumps({"type": "umap", "layers": [
        {"_umap_options": {"name": "Jalan"}, "features": [{"type": "Feature", "geometry": None, "properties": {"name": "Road"}}]},
        {"properties": {"name": "Titik Kumpul"}, "features": [{"type": "Feature", "geometry": None, "properties": {"name": "Field"}}, {"type": "Feature", "geometry": None, "properties": {}}]},
        {"_umap_options": {"name": "Jalan"}, "features": []}]}).encode()

    def test_layers_stay_separate(self):
        self.assertEqual(L.layers_in("map.umap", self.BACKUP), {"1. Jalan": 1, "2. Titik Kumpul": 2, "3. Jalan": 0})
        self.assertEqual([f["properties"].get("name") for f in L.read_layer("map.umap", self.BACKUP, "2. Titik Kumpul")], ["Field", None])

    def test_a_layer_inside_a_layer_is_found(self):
        backup = json.dumps({"type": "umap", "layers": [{"properties": {"name": "Group"}, "features": [], "layers": [{"properties": {"name": "Inside"}, "features": [{"properties": {}}]}]}]}).encode()
        self.assertEqual(L.layers_in("map.umap", backup), {"1. Group": 0, "2. Inside": 1})
        self.assertEqual(len(L.read_layer("map.umap", backup, "2. Inside")), 1)

    def test_other_files_have_no_layers(self):
        self.assertEqual(L.layers_in("a.csv", b"x"), {})
        self.assertEqual(L.layers_in("a.geojson", b'{"type":"FeatureCollection","features":[]}'), {})


if __name__ == "__main__":
    unittest.main()
