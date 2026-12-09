import unittest
from discovery import validate_discovery, config_payload, config_topic

class DiscoveryTests(unittest.TestCase):
    def test_sensor(self):
        item={"id":"temp","interval_ms":5000,"heartbeat_seconds":30,
              "discovery":validate_discovery({"enabled":True,"name":"Temperature","unit_of_measurement":"°C","device_class":"temperature"})}
        p=config_payload("synclogix","gateway",item)
        self.assertEqual(p["state_topic"],"synclogix/state/temp")
        self.assertEqual(p["expire_after"],100)
        self.assertEqual(p["availability_mode"],"all")
        self.assertIn("is number",p["availability"][1]["value_template"])
    def test_binary(self):
        d=validate_discovery({"enabled":True,"component":"binary_sensor"})
        p=config_payload("synclogix","gateway",{"id":"alarm","interval_ms":5000,"heartbeat_seconds":10,"discovery":d})
        self.assertEqual(p["payload_on"],"ON")
        self.assertIn("is boolean",p["availability"][1]["value_template"])
    def test_invalid(self):
        with self.assertRaises(ValueError):
            validate_discovery({"enabled":True,"component":"switch"})
        with self.assertRaises(ValueError):
            validate_discovery({"enabled":True,"component":"binary_sensor","unit_of_measurement":"V"})
        self.assertIsNone(validate_discovery({"enabled":False}))
