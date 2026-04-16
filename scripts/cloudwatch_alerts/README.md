# CloudWatch Alerts

Lists CloudWatch metric alarms currently in ALARM state (or any state) across one or all AWS regions. Shows the metric, threshold, and how long the alarm has been in its current state.

## Usage

```bash
# Show all ALARM state alarms in us-east-1 (default)
python cloudwatch_alerts.py

# Scan all regions
python cloudwatch_alerts.py --region all

# Show alarms in all states
python cloudwatch_alerts.py --region all --state all

# Filter by alarm name prefix
python cloudwatch_alerts.py --prefix "prod-"

# Use a named profile
python cloudwatch_alerts.py --region us-west-2 --profile readonly
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--region` | `us-east-1` | Region to scan, or `all` |
| `--profile` | — | AWS CLI profile name |
| `--state` | `ALARM` | `ALARM`, `OK`, `INSUFFICIENT_DATA`, `all` |
| `--prefix` | — | Filter alarms by name prefix |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "cloudwatch:DescribeAlarms",
    "ec2:DescribeRegions"
  ],
  "Resource": "*"
}
```

## Example Output

```
╭────────────────────────────────────────────────────────────────────────────────────────╮
│                    CloudWatch Alarms — ALARM STATE                                     │
├─────────────┬──────────────────────────────┬───────┬────────────────────┬─────────────┤
│ Region      │ Alarm Name                   │ State │ Metric / Namespace │ In State For│
├─────────────┼──────────────────────────────┼───────┼────────────────────┼─────────────┤
│ us-east-1   │ prod-api-cpu-high             │ ALARM │ CPUUtilization /   │ 2h 15m      │
│             │                              │       │ AWS/EC2            │             │
│ us-east-1   │ rds-connections-critical      │ ALARM │ DatabaseConnections│ 45m         │
│ eu-west-1   │ prod-sqs-queue-depth          │ ALARM │ ApproximateNumber… │ 1h 3m       │
╰─────────────┴──────────────────────────────┴───────┴────────────────────┴─────────────╯

ALARM: 3  OK: 0  INSUFFICIENT_DATA: 0  Total: 3
```
