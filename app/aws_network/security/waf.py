"""Regional count-only managed rule group on an ALB."""

from ..references import ref


def configure(s, add):
    if s.waf:
        metrics = dict(
            cloudwatch_metrics_enabled=True,
            metric_name=s.name,
            sampled_requests_enabled=False,
        )
        add(
            "wafv2_web_acl",
            scope="REGIONAL",
            name=s.name,
            default_action=[{"allow": [{}]}],
            visibility_config=[metrics],
            rule=[
                dict(
                    name="common",
                    priority=1,
                    override_action=[{"count": [{}]}],
                    visibility_config=[dict(metrics, metric_name=s.name + "Common")],
                    statement=[
                        dict(
                            managed_rule_group_statement=[
                                dict(
                                    name="AWSManagedRulesCommonRuleSet",
                                    vendor_name="AWS",
                                )
                            ]
                        )
                    ],
                )
            ],
        )
        add(
            "wafv2_web_acl_association",
            resource_arn=ref("lb", attr="arn"),
            web_acl_arn=ref("wafv2_web_acl", attr="arn"),
        )
