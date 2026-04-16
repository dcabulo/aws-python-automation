# Lambda: Cost Anomaly Alert

Receives AWS Cost Anomaly Detection events via SNS, parses the anomaly payload, classifies severity, and forwards a formatted human-readable alert to a target SNS topic (e.g., email subscription or PagerDuty).

## How it works

1. AWS Cost Anomaly Detection publishes to the source SNS topic (created by this stack)
2. The SNS topic triggers this Lambda
3. Lambda parses the anomaly, classifies it as LOW / MEDIUM / HIGH / CRITICAL
4. A formatted alert is published to `ALERT_TOPIC_ARN`

## Deploy with SAM

```bash
sam build
sam deploy \
  --stack-name cost-anomaly-alert \
  --parameter-overrides \
    AlertTopicArn="arn:aws:sns:us-east-1:123456789012:my-alert-topic" \
  --capabilities CAPABILITY_IAM
```

After deploying, find the `SourceTopicArn` in the stack outputs and configure it in **AWS Cost Management → Cost Anomaly Detection → Alert subscriptions**.

## Severity Classification

| Severity | Excess Spend |
|----------|-------------|
| `CRITICAL` | ≥ $1,000 |
| `HIGH` | ≥ $200 |
| `MEDIUM` | ≥ $50 |
| `LOW` | < $50 |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ALERT_TOPIC_ARN` | — | **Required.** SNS topic to send formatted alerts to |
| `CURRENCY` | `USD` | Currency label for the alert message |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": ["sns:Publish"],
  "Resource": "<AlertTopicArn>"
}
```

## Example Alert

```
[HIGH] AWS Cost Anomaly Detected

  Anomaly ID : 12a34b56-7c89-0d12-e345-f678901g2345
  Account    : 123456789012
  Service    : Amazon Elastic Compute Cloud
  Region     : us-east-1
  Start Date : 2024-03-15

  Expected   : USD 45.00
  Actual     : USD 312.50
  Excess     : USD 267.50  (+594%)

Review in AWS Console: https://console.aws.amazon.com/cost-management/home#/anomaly-detection
```
