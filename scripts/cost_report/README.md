# Cost Report

Pulls AWS Cost Explorer data for a given date range and generates a cost breakdown by service (or account/region). Outputs a rich console table with a visual bar chart, plus optional CSV/JSON export.

> **Note:** Cost Explorer must be enabled in your AWS account. There is a small API cost per request ($0.01 per query).

## Usage

```bash
# Last 30 days by service (default)
python cost_report.py

# Month-to-date, grouped by region
python cost_report.py --period mtd --group-by region

# Custom date range, export CSV
python cost_report.py --start 2024-01-01 --end 2024-01-31 --output csv

# Daily granularity, hide services under $1
python cost_report.py --granularity DAILY --min-cost 1.0

# Use a named profile
python cost_report.py --profile billing-ro
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--period` | `last30` | `last7`, `last30`, `mtd`, `last-month` |
| `--start` / `--end` | — | Custom date range (overrides `--period`) |
| `--granularity` | `MONTHLY` | `DAILY` or `MONTHLY` |
| `--group-by` | `service` | `service`, `account`, `region` |
| `--output` | `table` | `table`, `csv`, `json` |
| `--min-cost` | `0.0` | Exclude entries below this amount |
| `--profile` | — | AWS CLI profile name |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "ce:GetCostAndUsage"
  ],
  "Resource": "*"
}
```

## Example Output

```
╭─────────────────────────────────────────────────────────────────────────────╮
│               AWS Cost Report  [2024-03-01 → 2024-03-31]                    │
├──────────────────────────────────┬────────────┬──────────┬──────────────────┤
│ Service                          │ Cost (USD) │ % Total  │ Bar              │
├──────────────────────────────────┼────────────┼──────────┼──────────────────┤
│ Amazon Elastic Compute Cloud     │   1234.5600│  52.3%   │ ████████████████ │
│ Amazon Relational Database Serv… │    456.7800│  19.4%   │ ██████░░░░░░░░░░ │
│ Amazon Simple Storage Service    │    213.4500│   9.1%   │ ███░░░░░░░░░░░░░ │
│ AWS Lambda                       │     89.1200│   3.8%   │ █░░░░░░░░░░░░░░░ │
│ Amazon CloudFront                │     34.6700│   1.5%   │ ░░░░░░░░░░░░░░░░ │
╰──────────────────────────────────┴────────────┴──────────┴──────────────────╯

╭─────────────────────────────────────────╮
│  Grand Total:  2,358.1200 USD           │
╰─────────────────────────────────────────╯
```
