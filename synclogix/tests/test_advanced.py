import unittest
from advanced import validate_write,check_type,restore_items
class AdvancedTests(unittest.TestCase):
    def test_write_guard(self):
        req={"tag":"TestTag","value":1,"confirm":True}
        with self.assertRaises(ValueError): validate_write(req,{})
        with self.assertRaises(ValueError): validate_write(req,{"write_enabled":True})
        self.assertEqual(validate_write(req,{"write_enabled":True,"write_allowlist":["TestTag"]}),("TestTag",1))
        self.assertFalse(check_type("BOOL",1))
        self.assertTrue(check_type("DINT",1))
        self.assertFalse(check_type("SINT",128))
    def test_restore(self):
        self.assertEqual(restore_items({"schema":1,"subscriptions":[]}),{})
        with self.assertRaises(ValueError): restore_items({"schema":2,"subscriptions":[]})
