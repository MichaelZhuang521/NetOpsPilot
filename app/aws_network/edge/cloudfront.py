"""Disabled HTTPS CloudFront distribution for an external origin."""


def configure(s, add):
    if s.cdn_origin:
        add(
            "cloudfront_distribution",
            enabled=False,
            is_ipv6_enabled=True,
            origin=[
                dict(
                    domain_name=s.cdn_origin,
                    origin_id="origin",
                    custom_origin_config=[
                        dict(
                            http_port=80,
                            https_port=443,
                            origin_protocol_policy="https-only",
                            origin_ssl_protocols=["TLSv1.2"],
                        )
                    ],
                )
            ],
            default_cache_behavior=[
                dict(
                    target_origin_id="origin",
                    viewer_protocol_policy="redirect-to-https",
                    allowed_methods=["GET", "HEAD"],
                    cached_methods=["GET", "HEAD"],
                    cache_policy_id="4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
                )
            ],
            restrictions=[dict(geo_restriction=[dict(restriction_type="none")])],
            viewer_certificate=[dict(cloudfront_default_certificate=True)],
        )
