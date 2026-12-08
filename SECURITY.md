# Security and deployment

This is supervision software, not a safety system. PLC interlocks remain independent. Do not expose MQTT or CIP to the internet. Use a dedicated authenticated MQTT account and broker ACLs limiting request publishing and response reading to trusted clients. MQTT is plaintext unless TLS is configured (TLS not implemented in 0.1.0). Use a trusted isolated LAN. Any client with request permissions can read accessible tags. No writes in 0.1.0.

Keep HA protection mode on. No host network, privileged capabilities, Docker socket, HA config mount or Supervisor API. Containers share host resources. Queue, payload and request rate limits reduce, not eliminate, resource and PLC load. Catalog upload can be expensive on older controllers. Initial test should be one read only, outside critical operations. Stop the add-on if PLC or HA performance changes. No autonomous polling in 0.1.0.

Diagnostics omit configuration and tag values, but logs and responses may contain private information. Review before sharing. Back up before upgrades; disable automatic upgrades during testing. The Supervisor captures stdout; this version does not accumulate its own persistent logs.
