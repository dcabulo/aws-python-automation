"""
Lambda: EC2 Auto Stop
Stops all EC2 instances that do NOT have the tag Environment=prod.
Triggered on a schedule (e.g., EventBridge cron at 20:00 UTC daily).
"""

import json
import logging
import os
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

EC2_REGIONS = os.environ.get("EC2_REGIONS", "us-east-1").split(",")
PROTECTED_TAG_KEY = os.environ.get("PROTECTED_TAG_KEY", "Environment")
PROTECTED_TAG_VALUE = os.environ.get("PROTECTED_TAG_VALUE", "prod")
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"


def get_stoppable_instances(ec2: Any, region: str) -> list[dict[str, Any]]:
    """
    Return running instances that lack the protected tag.
    An instance is protected if it has PROTECTED_TAG_KEY=PROTECTED_TAG_VALUE.
    """
    stoppable: list[dict[str, Any]] = []

    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
    ):
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {t["Key"]: t["Value"] for t in instance.get("Tags", [])}
                if tags.get(PROTECTED_TAG_KEY) == PROTECTED_TAG_VALUE:
                    logger.info(
                        "Skipping protected instance",
                        extra={
                            "instance_id": instance["InstanceId"],
                            "region": region,
                            "tag": f"{PROTECTED_TAG_KEY}={PROTECTED_TAG_VALUE}",
                        },
                    )
                    continue

                stoppable.append(
                    {
                        "instance_id": instance["InstanceId"],
                        "name": tags.get("Name", "unnamed"),
                        "region": region,
                        "environment": tags.get(PROTECTED_TAG_KEY, "untagged"),
                    }
                )

    return stoppable


def stop_instances(ec2: Any, instance_ids: list[str], region: str) -> list[str]:
    """Stop a list of instances. Returns the IDs that were successfully stopped."""
    if not instance_ids:
        return []

    if DRY_RUN:
        logger.info(
            "DRY_RUN enabled — would stop instances",
            extra={"instance_ids": instance_ids, "region": region},
        )
        return instance_ids

    try:
        response = ec2.stop_instances(InstanceIds=instance_ids)
        stopped = [s["InstanceId"] for s in response.get("StoppingInstances", [])]
        logger.info(
            "Stop initiated",
            extra={"stopped": stopped, "region": region},
        )
        return stopped
    except ClientError as e:
        logger.error(
            "Failed to stop instances",
            extra={"error": str(e), "instance_ids": instance_ids, "region": region},
        )
        return []


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Lambda entrypoint.
    Returns a summary dict with counts per region.
    """
    logger.info("EC2 auto-stop invoked", extra={"event": event, "dry_run": DRY_RUN})

    summary: dict[str, Any] = {
        "dry_run": DRY_RUN,
        "regions": {},
        "total_stopped": 0,
        "errors": [],
    }

    for region in EC2_REGIONS:
        region = region.strip()
        logger.info("Scanning region", extra={"region": region})

        try:
            ec2 = boto3.client("ec2", region_name=region)
            stoppable = get_stoppable_instances(ec2, region)

            if not stoppable:
                summary["regions"][region] = {"stopped": 0, "skipped_protected": 0}
                continue

            instance_ids = [i["instance_id"] for i in stoppable]
            stopped = stop_instances(ec2, instance_ids, region)

            summary["regions"][region] = {
                "stopped": len(stopped),
                "instance_ids": stopped,
            }
            summary["total_stopped"] += len(stopped)

        except (BotoCoreError, ClientError) as e:
            msg = f"Error in region {region}: {e}"
            logger.error(msg)
            summary["errors"].append(msg)
            summary["regions"][region] = {"error": str(e)}

    logger.info("EC2 auto-stop complete", extra={"summary": summary})

    return {
        "statusCode": 200,
        "body": json.dumps(summary),
    }
