"""Deliver VPC traffic records to a dedicated S3 bucket."""

from ..references import ref


def configure(s, add, vpc):
    if s.flow_logs:
        add("s3_bucket", "logs", bucket_prefix=s.name + "-flows-", force_destroy=False)
        bucket = ref("s3_bucket", "logs")
        add(
            "s3_bucket_public_access_block",
            bucket=bucket,
            block_public_acls=True,
            block_public_policy=True,
            ignore_public_acls=True,
            restrict_public_buckets=True,
        )
        add(
            "flow_log",
            vpc_id=vpc,
            traffic_type="ALL",
            log_destination_type="s3",
            log_destination=ref("s3_bucket", "logs", "arn"),
            depends_on=["aws_s3_bucket_public_access_block.main"],
        )
