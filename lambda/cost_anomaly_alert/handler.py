"""
Lambda: Cost Anomaly Alert
Triggered by AWS Cost Anomaly Detection via SNS.
Parses the anomaly payload and forwards a formatted alert to a target SNS topic.
"""

import json
import logging
import os
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

ALERT_TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")
CURRENCY = os.environ.get("CURRENCY", "USD")


def parse_anomaly_record(sns_message: str) -> dict[str, Any]:
    """
    Parse the SNS message body sent by Cost Anomaly Detection.
    Returns a normalised dict with the key fields we care about.
    """
    try:
        payload = json.loads(sns_message)
    except json.JSONDecodeError:
        logger.warning("Could not parse SNS message as JSON", extra={"raw": sns_message[:200]})
        return {"raw": sns_message}

    # The anomaly detection payload nests the detail inside 'anomalyDetails'
    detail = payload.get("anomalyDetails", payload)

    anomaly_id = detail.get("anomalyId", "unknown")
    account_id = detail.get("accountId", "unknown")
    service = detail.get("rootCauses", [{}])[0].get("service", "unknown") if detail.get("rootCauses") else "unknown"
    region = detail.get("rootCauses", [{}])[0].get("region", "unknown") if detail.get("rootCauses") else "unknown"

    impact = detail.get("impact", {})
    expected = impact.get("expectedSpend", 0)
    actual = impact.get("totalActualSpend", 0)
    max_excess = impact.get("maxImpact", 0)

    date_interval = detail.get("anomalyStartDate", "unknown")

    return {
        "anomaly_id": anomaly_id,
        "account_id": account_id,
        "service": service,
        "region": region,
        "expected_spend": float(expected),
        "actual_spend": float(actual),
        "max_excess": float(max_excess),
        "start_date": date_interval,
        "severity": classify_severity(float(max_excess)),
    }


def classify_severity(excess_amount: float) -> str:
    """Classify anomaly severity by excess spend amount."""
    if excess_amount >= 1000:
        return "CRITICAL"
    if excess_amount >= 200:
        return "HIGH"
    if excess_amount >= 50:
        return "MEDIUM"
    return "LOW"


def build_alert_message(anomaly: dict[str, Any]) -> str:
    """Format a human-readable alert message."""
    excess = anomaly["actual_spend"] - anomaly["expected_spend"]
    lines = [
        f"[{anomaly['severity']}] AWS Cost Anomaly Detected",
        "",
        f"  Anomaly ID : {anomaly['anomaly_id']}",
        f"  Account    : {anomaly['account_id']}",
        f"  Service    : {anomaly['service']}",
        f"  Region     : {anomaly['region']}",
        f"  Start Date : {anomaly['start_date']}",
        "",
        f"  Expected   : {CURRENCY} {anomaly['expected_spend']:,.2f}",
        f"  Actual     : {CURRENCY} {anomaly['actual_spend']:,.2f}",
        f"  Excess     : {CURRENCY} {excess:,.2f}  (+{(excess / anomaly['expected_spend'] * 100) if anomaly['expected_spend'] else 0:.0f}%)",
        "",
        "Review in AWS Console: https://console.aws.amazon.com/cost-management/home#/anomaly-detection",
    ]
    return "\n".join(lines)


def publish_alert(sns_client: Any, topic_arn: str, anomaly: dict[str, Any]) -> None:
    """Publish the formatted alert to the target SNS topic."""
    message = build_alert_message(anomaly)
    subject = f"[{anomaly['severity']}] AWS Cost Anomaly — {anomaly['service']} / {anomaly['account_id']}"

    try:
        sns_client.publish(
            TopicArn=topic_arn,
            Subject=subject[:100],
            Message=message,
            MessageAttributes={
                "severity": {
                    "DataType": "String",
                    "StringValue": anomaly["severity"],
                },
                "service": {
                    "DataType": "String",
                    "StringValue": anomaly.get("service", "unknown"),
                },
            },
        )
        logger.info("Alert published", extra={"topic_arn": topic_arn, "severity": anomaly["severity"]})
    except ClientError as e:
        logger.error("Failed to publish alert", extra={"error": str(e), "topic_arn": topic_arn})
        raise


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Lambda entrypoint.
    Processes one or more SNS records from Cost Anomaly Detection.
    """
    if not ALERT_TOPIC_ARN:
        logger.error("ALERT_TOPIC_ARN environment variable not set")
        return {"statusCode": 500, "body": "ALERT_TOPIC_ARN not configured"}

    sns_client = boto3.client("sns")
    processed = 0
    errors: list[str] = []

    records = event.get("Records", [])
    logger.info("Processing cost anomaly event", extra={"record_count": len(records)})

    for record in records:
        try:
            sns_body = record.get("Sns", {}).get("Message", "{}")
            anomaly = parse_anomaly_record(sns_body)

            logger.info(
                "Anomaly parsed",
                extra={
                    "anomaly_id": anomaly.get("anomaly_id"),
                    "severity": anomaly.get("severity"),
                    "actual_spend": anomaly.get("actual_spend"),
                    "service": anomaly.get("service"),
                },
            )

            publish_alert(sns_client, ALERT_TOPIC_ARN, anomaly)
            processed += 1

        except (BotoCoreError, ClientError, KeyError, ValueError) as e:
            msg = f"Error processing record: {e}"
            logger.error(msg, extra={"record": str(record)[:200]})
            errors.append(msg)

    response_body = {
        "processed": processed,
        "errors": errors,
    }

    logger.info("Cost anomaly alert complete", extra=response_body)

    return {
        "statusCode": 200 if not errors else 207,
        "body": json.dumps(response_body),
    }
