# aws-python-automation

![Python](https://img.shields.io/badge/Python-3.9%2B-blue?logo=python&logoColor=white)
![boto3](https://img.shields.io/badge/boto3-1.34%2B-orange?logo=amazon-aws&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-Lambda%20%7C%20EC2%20%7C%20S3%20%7C%20ECR%20%7C%20CloudWatch-232F3E?logo=amazon-aws&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

Production-grade Python automation scripts for AWS — built for real-world DevOps workflows.  
Each script is a standalone CLI tool using `boto3` and `rich`, ready to run with an AWS profile.

---

## Scripts

| Script | Description | Key AWS Services |
|--------|-------------|-----------------|
| [`ec2_inventory`](scripts/ec2_inventory/) | List all EC2 instances across regions with state, type, IPs, and tags | EC2 |
| [`cost_report`](scripts/cost_report/) | Break down AWS spend by service/account/region with bar chart summary | Cost Explorer |
| [`ecr_cleanup`](scripts/ecr_cleanup/) | Delete untagged ECR images older than N days (`--dry-run` supported) | ECR |
| [`cloudwatch_alerts`](scripts/cloudwatch_alerts/) | List alarms in ALARM state across all regions with age and threshold | CloudWatch |
| [`s3_bucket_audit`](scripts/s3_bucket_audit/) | Audit S3 buckets for public access, versioning, encryption, and logging | S3 |

## Lambda Functions

| Function | Description | Trigger |
|----------|-------------|---------|
| [`ec2_auto_stop`](lambda/ec2_auto_stop/) | Stop non-prod EC2 instances on a schedule | EventBridge cron |
| [`cost_anomaly_alert`](lambda/cost_anomaly_alert/) | Parse Cost Anomaly Detection events and forward formatted alerts | SNS |

---

## Quick Start

### 1. Install dependencies

```bash
git clone https://github.com/gcabulo/aws-python-automation.git
cd aws-python-automation
pip install -r requirements.txt
```

### 2. Configure AWS credentials

```bash
# Option A — AWS CLI named profile
aws configure --profile my-profile

# Option B — environment variables
export AWS_ACCESS_KEY_ID=...
export AWS_SECRET_ACCESS_KEY=...
export AWS_DEFAULT_REGION=us-east-1
```

### 3. Run a script

```bash
python scripts/ec2_inventory/ec2_inventory.py --region us-east-1 --profile my-profile
python scripts/cost_report/cost_report.py --period mtd
python scripts/s3_bucket_audit/s3_bucket_audit.py --risk HIGH
```

---

## EC2 Inventory

Lists instances across one or all regions with state, type, IPs, environment tag, and launch age.

```bash
# All regions, export to CSV
python scripts/ec2_inventory/ec2_inventory.py --region all --output csv

# Running instances only
python scripts/ec2_inventory/ec2_inventory.py --region us-east-1 --state running
```

**Example output:**

```
╭──────────────────────────────────────────────────────────────────────────────────────╮
│                               EC2 Instance Inventory                                 │
├─────────────┬─────────────────────┬──────────────────────┬─────────┬────────────────┤
│ Region      │ Instance ID         │ Name                 │ State   │ Type           │
├─────────────┼─────────────────────┼──────────────────────┼─────────┼────────────────┤
│ us-east-1   │ i-0abc123def456789  │ api-server-prod-1    │ running │ t3.medium      │
│ us-east-1   │ i-0def456abc123789  │ worker-prod-2        │ running │ c5.large       │
│ us-east-1   │ i-0fed789abc123456  │ bastion-host         │ stopped │ t3.micro       │
│ eu-west-1   │ i-0aaa111bbb222ccc  │ staging-web-1        │ running │ t3.small       │
╰─────────────┴─────────────────────┴──────────────────────┴─────────┴────────────────╯
Total: 4  Running: 3  Stopped: 1
```

**IAM required:** `ec2:DescribeInstances`, `ec2:DescribeRegions`

---

## Cost Report

Queries Cost Explorer and renders a spend breakdown with proportional bar chart. Supports daily/monthly granularity and grouping by service, account, or region.

```bash
# Last 30 days by service
python scripts/cost_report/cost_report.py --period last30

# Month-to-date by region
python scripts/cost_report/cost_report.py --period mtd --group-by region

# Custom range, hide entries under $1
python scripts/cost_report/cost_report.py --start 2024-01-01 --end 2024-01-31 --min-cost 1.0
```

**Example output:**

```
╭─────────────────────────────────────────────────────────────────────╮
│              AWS Cost Report  [2024-03-01 → 2024-03-31]             │
├──────────────────────────────────┬────────────┬────────┬────────────┤
│ Service                          │ Cost (USD) │ %Total │ Bar        │
├──────────────────────────────────┼────────────┼────────┼────────────┤
│ Amazon Elastic Compute Cloud     │  1234.5600 │  52.3% │ ████████   │
│ Amazon RDS                       │   456.7800 │  19.4% │ ████░░░░   │
│ Amazon S3                        │   213.4500 │   9.1% │ ██░░░░░░   │
│ AWS Lambda                       │    89.1200 │   3.8% │ █░░░░░░░   │
╰──────────────────────────────────┴────────────┴────────┴────────────╯
  Grand Total:  2,358.12 USD
```

**IAM required:** `ce:GetCostAndUsage`

---

## ECR Cleanup

Finds untagged images older than N days and deletes them. Use `--dry-run` first to preview.

```bash
# Preview — no deletions
python scripts/ecr_cleanup/ecr_cleanup.py --region us-east-1 --days 30 --dry-run

# Delete untagged images older than 14 days from repos starting with "my-app"
python scripts/ecr_cleanup/ecr_cleanup.py --region us-east-1 --days 14 --repo my-app
```

**Example output:**

```
╭───────────────────────────────────────────────────────────────────╮
│                    Stale Untagged ECR Images                       │
├────────────────────┬───────────────────────┬──────────┬───────────┤
│ Repository         │ Digest (short)        │ Size(MB) │ Age       │
├────────────────────┼───────────────────────┼──────────┼───────────┤
│ my-app/backend     │ sha256:a1b2c3d4e5...  │   234.50 │ 45d       │
│ my-app/worker      │ sha256:c3d4e5f6a1...  │    98.70 │ 72d       │
╰────────────────────┴───────────────────────┴──────────┴───────────╯
2 image(s) to delete, 333.2 MB reclaimable.
```

**IAM required:** `ecr:DescribeRepositories`, `ecr:DescribeImages`, `ecr:BatchDeleteImage`

---

## CloudWatch Alerts

Polls alarms in ALARM state across all regions. Useful as a quick ops health check.

```bash
python scripts/cloudwatch_alerts/cloudwatch_alerts.py --region all
python scripts/cloudwatch_alerts/cloudwatch_alerts.py --region us-east-1 --state all
```

**Example output:**

```
╭────────────────────────────────────────────────────────────────────────────────────╮
│                     CloudWatch Alarms — ALARM STATE                                │
├─────────────┬──────────────────────────────┬───────┬─────────────────────────────┤
│ Region      │ Alarm Name                   │ State │ In State For                │
├─────────────┼──────────────────────────────┼───────┼─────────────────────────────┤
│ us-east-1   │ prod-api-cpu-high             │ ALARM │ 2h 15m                      │
│ us-east-1   │ rds-connections-critical      │ ALARM │ 45m                         │
│ eu-west-1   │ prod-sqs-queue-depth          │ ALARM │ 1h 3m                       │
╰─────────────┴──────────────────────────────┴───────┴─────────────────────────────╯
ALARM: 3  OK: 0  INSUFFICIENT_DATA: 0  Total: 3
```

**IAM required:** `cloudwatch:DescribeAlarms`, `ec2:DescribeRegions`

---

## S3 Bucket Audit

Checks every bucket for the four key security controls and outputs a risk-ranked table.

```bash
python scripts/s3_bucket_audit/s3_bucket_audit.py
python scripts/s3_bucket_audit/s3_bucket_audit.py --risk HIGH
```

**Example output:**

```
╭────────────────────────────────────────────────────────────────────────────────────╮
│                            S3 Bucket Security Audit                                │
├─────────────────────────────┬───────────┬──────┬────────────┬──────────────────────┤
│ Bucket Name                 │ Region    │ Risk │ Encryption │ Versioning           │
├─────────────────────────────┼───────────┼──────┼────────────┼──────────────────────┤
│ my-public-assets-bucket     │ us-east-1 │ HIGH │ None       │ Disabled             │
│ prod-app-backups-2024       │ us-east-1 │ OK   │ aws:kms    │ Enabled              │
│ staging-config-store        │ eu-west-1 │MEDIUM│ AES256     │ Disabled             │
╰─────────────────────────────┴───────────┴──────┴────────────┴──────────────────────╯
HIGH: 1  MEDIUM: 1  OK: 1  Total: 3
```

**IAM required:** `s3:ListAllMyBuckets`, `s3:GetBucketLocation`, `s3:GetBucketPublicAccessBlock`, `s3:GetBucketVersioning`, `s3:GetEncryptionConfiguration`, `s3:GetBucketLogging`

---

## Lambda: EC2 Auto Stop

Stops non-prod EC2 instances on a schedule. Deploy with AWS SAM.

```bash
cd lambda/ec2_auto_stop
sam build && sam deploy --guided
```

See [lambda/ec2_auto_stop/README.md](lambda/ec2_auto_stop/README.md) for full deploy instructions.

---

## Lambda: Cost Anomaly Alert

Parses Cost Anomaly Detection events and forwards formatted HIGH/CRITICAL alerts to SNS.

```bash
cd lambda/cost_anomaly_alert
sam build && sam deploy --guided
```

See [lambda/cost_anomaly_alert/README.md](lambda/cost_anomaly_alert/README.md) for full deploy instructions.

---

## Requirements

```
boto3>=1.34.0
botocore>=1.34.0
rich>=13.7.0
```

Install: `pip install -r requirements.txt`

Python 3.9+ required (uses `|` union type hints and `str | None` syntax).

---

## Author

**Diego Cabulo** — DevOps / Cloud Engineer  
6 years building on AWS: Lambda, ECS Fargate, EC2, S3, DynamoDB, CloudWatch, Control Tower, IAM Identity Center  
Currently: Advanced Automation Consultant at Axity

- **Email:** gcabulo@gmail.com  
- Open to remote DevOps / Cloud Engineering roles and Upwork contracts
