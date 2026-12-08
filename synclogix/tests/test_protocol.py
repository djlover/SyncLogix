import unittest
from protocol import decode, read_tags, page

class ProtocolTests(unittest.TestCase):
    def test_single(self):
        self.assertEqual(read_tags(decode(b'{"id":"r1","tag":"ExampleTag"}')), ["ExampleTag"])
    def test_multi(self):
        self.assertEqual(read_tags({"tags":["Program:Main.Tag[0]","Array[2]{10}"]}), ["Program:Main.Tag[0]","Array[2]{10}"])
    def test_bad(self):
        for req in ({"tag":"a","tags":["b"]},{"tags":[]},{"tag":"a{101}"},{"tag":"a/#"},{"tag":3}):
            with self.assertRaises(ValueError):
                read_tags(req)
        with self.assertRaises(ValueError):
            decode(b'{"id":"#"}')
        with self.assertRaises(ValueError):
            page({"limit":201})

if __name__ == "__main__":
    unittest.main()
