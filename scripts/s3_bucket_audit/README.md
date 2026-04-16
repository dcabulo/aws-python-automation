# S3 Bucket Audit

Audits all S3 buckets in an account for key security controls: public access block settings, versioning, default encryption, and server access logging. Buckets are ranked HIGH / MEDIUM / OK based on findings.

## Usage

```bash
# Audit all buckets
python s3_bucket_audit.py

# Show only high-risk buckets
python s3_bucket_audit.py --risk HIGH

# Filter by region and use a named profile
python s3_bucket_audit.py --region us-east-1 --profile security-ro

# Increase parallelism for large accounts
python s3_bucket_audit.py --workers 20
```

## Risk Classification

| Risk Level | Conditions |
|------------|-----------|
| `HIGH` | Public ACL allowed OR public policy allowed OR no encryption |
| `MEDIUM` | No versioning or no logging (but not public and encrypted) |
| `OK` | All checks pass |

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--profile` | — | AWS CLI profile name |
| `--region` | all | Filter by bucket region |
| `--risk` | `all` | Show only `HIGH`, `MEDIUM`, or `OK` |
| `--workers` | `10` | Parallel workers for bucket scanning |

## Required IAM Permissions

```json
{
  "Effect": "Allow",
  "Action": [
    "s3:ListAllMyBuckets",
    "s3:GetBucketLocation",
    "s3:GetBucketPublicAccessBlock",
    "s3:GetBucketVersioning",
    "s3:GetEncryptionConfiguration",
    "s3:GetBucketLogging"
  ],
  "Resource": "*"
}
```

## Example Output

```
Auditing 24 bucket(s) with 10 workers...

╭──────────────────────────────────────────────────────────────────────────────────────────────╮
│                                  S3 Bucket Security Audit                                    │
├─────────────────────────────┬───────────┬──────┬────────────┬─────────────┬──────────────────┤
│ Bucket Name                 │ Region    │ Risk │ Public ACL │ Versioning  │ Encryption        │
├─────────────────────────────┼───────────┼──────┼────────────┼─────────────┼──────────────────┤
│ my-public-assets-bucket     │ us-east-1 │ HIGH │ NO         │ Disabled    │ None              │
│ old-dev-data-dump           │ us-east-1 │ HIGH │ YES        │ Disabled    │ None              │
│ prod-app-backups-2024       │ us-east-1 │ OK   │ YES        │ Enabled     │ aws:kms           │
│ staging-config-store        │ eu-west-1 │MEDIUM│ YES        │ Disabled    │ AES256            │
╰─────────────────────────────┴───────────┴──────┴────────────┴─────────────┴──────────────────╯

HIGH: 2  MEDIUM: 1  OK: 21  Total: 24
```
