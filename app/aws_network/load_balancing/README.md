# Load Balancing modules

[Resource index](../RESOURCES.md) · [Design guide](../README.md)

| Implementation | Responsibility | Example input fields |
|---|---|---|
| [listener.py](listener.py) | Internal ALB or NLB, targets, listener and optional PrivateLink service. | balancer, certificate, endpoints_service, name, targets, zones |
