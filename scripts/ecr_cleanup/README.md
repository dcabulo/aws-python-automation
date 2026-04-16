# ECR Cleanup

Deletes untagged (digest-only) images from ECR repositories that are older than N days. Supports `--dry-run` to preview deletions without making any changes.

## Usage

```bash
# Preview what would be deleted (no changes made)
python ecr_cleanup.py --region us-east-1 --days 30 --dry-run

# Delete untagged images older than 14 days
python ecr_cleanup.py --region us-east-1 --days 14

# Scope to repos with a specific name prefix, skip confirmation
python ecr_cleanup.py --region us-east-1 --repo my-app --no-confirm

# Use a named profile
python ecr_cleanup.py --region eu-west-1 --profile ecr-admin
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--region` | `us-east-1` | AWS region |
| `--profile` | — | AWS CLI profile name |
| `--days` | `30` | Age threshold in days |
| `--repo` | all | Repository name prefix filter |
| `--dry-run` | false | Preview deletions without executing |
| `--no-confirm` | false | Skip the `[y/N]` confirmation prompt |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "ecr:DescribeRepositories",
    "ecr:DescribeImages",
    "ecr:BatchDeleteImage"
  ],
  "Resource": "*"
}
```

## Example Output

```
Scanning ECR in us-east-1 for untagged images older than 30 days...
Found 8 repository/repositories to scan.

╭──────────────────────────────────────────────────────────────────────────────╮
│                         Stale Untagged ECR Images                            │
├────────────────────────┬───────────────────────┬──────────┬──────────┬───────┤
│ Repository             │ Digest (short)        │ Size(MB) │ Pushed   │ Age   │
├────────────────────────┼───────────────────────┼──────────┼──────────┼───────┤
│ my-app/backend         │ sha256:a1b2c3d4e5f6... │   234.50 │ 2024-02  │ 45d   │
│ my-app/backend         │ sha256:b2c3d4e5f6a1... │   231.20 │ 2024-02  │ 38d   │
│ my-app/worker          │ sha256:c3d4e5f6a1b2... │    98.70 │ 2024-01  │ 72d   │
╰────────────────────────┴───────────────────────┴──────────┴──────────┴───────╯

3 image(s) to delete, 564.4 MB reclaimable.

Proceed with deletion? [y/N]
```
