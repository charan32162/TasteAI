from io import BytesIO
from zipfile import ZipFile
import unittest
from tasteai.food_reference import ingest, lookup, number, catalog


class ReferenceTests(unittest.TestCase):
    def test_reference_is_not_a_menu(self):
        self.assertEqual(len(catalog()), 186)
        food = lookup("chicken biriyani")["foods"][0]
        self.assertEqual(food["id"], "1099366")
        self.assertEqual(food["per_100g"]["kcal"], 103)
        self.assertTrue(food["components"])
        self.assertNotIn("price", food)
        self.assertNotIn("vegetarian", food)
        self.assertEqual(lookup("unlisted-dish")["matches"], 0)

    def test_quarantine_and_incremental_reuse(self):
        with ZipFile(BytesIO(), "w") as archive:
            archive.writestr("food.csv", "fdc_id,description,data_type\n1,Dosa,survey_fndds_food\n1,Dosa,survey_fndds_food\n")
            archive.writestr("food_nutrient.csv", "fdc_id,nutrient_id,amount\n1,1008,NaN\n")
            archive.writestr("input_food.csv", "fdc_id,sr_description,seq_num,gram_weight\n1,Rice,1,15\n")
            records, rejected = ingest(archive)
            self.assertEqual(len(rejected), 2)
            self.assertIsNone(records["1"]["per_100g"]["kcal"])
            self.assertEqual(records["1"]["components"], [[1, "Rice", 15.]])
            self.assertIs(ingest(archive, records)[0]["1"], records["1"])
        self.assertIsNone(number(""))
        with self.assertRaises(ValueError):
            number("-2")
