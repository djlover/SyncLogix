import unittest
import tempfile
from pathlib import Path
from subscriptions import Subscriptions, validate

class SubscriptionTests(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"subscriptions.json"
            s = Subscriptions(p)
            s.add({"id":"r","tag":"Example.Value"})
            s.add({"id":"temp","tag":"Example","persist":False})
            t = Subscriptions(p)
            self.assertEqual(list(t.items), ["r"])
            self.assertTrue(t.remove("r"))
            self.assertFalse(Subscriptions(p).items)
    def test_bounds(self):
        for req in ({"id":"#","tag":"x"},{"id":"r","tag":"x","interval_ms":100},
                    {"id":"r","tag":"x","persist":"yes"}):
            with self.assertRaises(ValueError):
                validate(req)
    def test_change_and_heartbeat(self):
        with tempfile.TemporaryDirectory() as d:
            s = Subscriptions(Path(d)/"s.json")
            s.add({"id":"r","tag":"X"})
            self.assertEqual(s.due(10), ["r"])
            s.advance("r",10)
            self.assertEqual(s.due(11), [])
            data = {"value":1,"quality":"good"}
            self.assertTrue(s.should_publish("r",data,10))
            s.mark_sent("r",data,10)
            self.assertFalse(s.should_publish("r",data,11))
            self.assertTrue(s.should_publish("r",data,40))
            self.assertTrue(s.should_publish("r",{"value":None,"quality":"bad"},11))
