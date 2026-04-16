# Lambda: EC2 Auto Stop

Stops all running EC2 instances that do **not** have the tag `Environment=prod`. Designed to run on a daily schedule via EventBridge to cut costs in non-production environments.

## How it works

1. EventBridge triggers the function on a cron schedule (default: 20:00 UTC)
2. The function scans all configured regions for running instances
3. Instances tagged `Environment=prod` are skipped
4. All other running instances are stopped
5. Results are logged to CloudWatch Logs in structured JSON

## Deploy with SAM

```bash
# Build and deploy (interactive)
sam build
sam deploy --guided

# Deploy with parameters
sam deploy \
  --stack-name ec2-auto-stop \
  --parameter-overrides \
    Ec2Regions="us-east-1,eu-west-1" \
    ProtectedTagKey="Environment" \
    ProtectedTagValue="prod" \
    DryRun="true" \
  --capabilities CAPABILITY_IAM
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `EC2_REGIONS` | `us-east-1` | Comma-separated regions to scan |
| `PROTECTED_TAG_KEY` | `Environment` | Tag key that marks protected instances |
| `PROTECTED_TAG_VALUE` | `prod` | Tag value that marks protected instances |
| `DRY_RUN` | `false` | If `true`, logs actions but does not stop instances |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "ec2:DescribeInstances",
    "ec2:StopInstances"
  ],
  "Resource": "*"
}
```

## Test Event

```json
{
  "source": "aws.events",
  "detail-type": "Scheduled Event"
}
```
