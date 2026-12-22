# Edge modules

[Resource index](../RESOURCES.md) · [Design guide](../README.md)

| Implementation | Responsibility | Example input fields |
|---|---|---|
| [accelerator.py](accelerator.py) | Disabled global accelerator with TLS endpoint group. | accelerator, name, region |
| [cloudfront.py](cloudfront.py) | Disabled HTTPS CloudFront distribution for an external origin. | cdn_origin |
