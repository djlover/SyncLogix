import unittest
from catalog import build_catalog, describe

class CatalogTests(unittest.TestCase):
    def test_structure(self):
        tags = {"Pi":{"tag_type":"struct","data_type":{"name":"ExampleUDT","attributes":["Value"],"internal_tags":{"Value":{"tag_type":"atomic","data_type":"REAL"},"hidden":{"data_type":"DINT"}}}}}
        roots, children = build_catalog(tags)
        self.assertEqual(roots[0]["type"], "ExampleUDT")
        self.assertTrue(roots[0]["expandable"])
        self.assertEqual(children["Pi"][0]["name"], "Pi.Value")
        self.assertEqual(children["Pi"][0]["type"], "REAL")
        self.assertEqual(len(children["Pi"]), 1)
    def test_array(self):
        row = describe("Array", {"data_type":"DINT","dimensions":[12,0,0]})
        self.assertEqual(row["dimensions"], [12])
        self.assertFalse(row["expandable"])
    def test_unknown(self):
        self.assertEqual(describe("X", {})["type"], "Unknown")
