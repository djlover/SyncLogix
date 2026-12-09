import unittest
from advanced import write_matches
class ReadbackTests(unittest.TestCase):
    def test_real(self):
        self.assertTrue(write_matches("REAL",0.1,0.10000000149011612))
        self.assertFalse(write_matches("REAL",0.1,0.2))
    def test_bool(self):
        self.assertTrue(write_matches("BOOL",True,True))
        self.assertFalse(write_matches("BOOL",True,1))
    def test_int(self):
        self.assertTrue(write_matches("DINT",10,10))
        self.assertFalse(write_matches("DINT",10,11))
