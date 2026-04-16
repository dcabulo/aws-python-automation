# EC2 Inventory

Lists all EC2 instances across one or all AWS regions, showing instance state, type, private/public IPs, tags, and how long ago each instance launched.

## Usage

```bash
# Single region, table output
python ec2_inventory.py --region us-east-1

# All regions
python ec2_inventory.py --region all

# Filter to running instances only, export CSV
python ec2_inventory.py --region all --state running --output csv

# Use a named AWS profile
python ec2_inventory.py --region eu-west-1 --profile my-profile
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--region` | `us-east-1` | Region to scan, or `all` |
| `--profile` | — | AWS CLI profile name |
| `--state` | `all` | Filter by state: `running`, `stopped`, `all` |
| `--output` | `table` | `table`, `csv`, or `json` |
| `--out-file` | auto | Output file path (csv/json modes) |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "ec2:DescribeInstances",
    "ec2:DescribeRegions"
  ],
  "Resource": "*"
}
```

## Example Output

```
╭─────────────────────────────────────────────────────────────────────────────────────────────────╮
│                                    EC2 Instance Inventory                                       │
├─────────────┬─────────────────────┬──────────────────────┬─────────┬───────────┬───────────────┤
│ Region      │ Instance ID         │ Name                 │ State   │ Type      │ Launched      │
├─────────────┼─────────────────────┼──────────────────────┼─────────┼───────────┼───────────────┤
│ us-east-1   │ i-0abc123def456789  │ api-server-prod-1    │ running │ t3.medium │ 12d ago       │
│ us-east-1   │ i-0def456abc123789  │ worker-prod-2        │ running │ c5.large  │ 5d ago        │
│ us-east-1   │ i-0fed789abc123456  │ bastion-host         │ stopped │ t3.micro  │ 45d ago       │
│ eu-west-1   │ i-0aaa111bbb222ccc  │ staging-web-1        │ running │ t3.small  │ 2h ago        │
╰─────────────┴─────────────────────┴──────────────────────┴─────────┴───────────┴───────────────╯

Total: 4  Running: 3  Stopped: 1
```
