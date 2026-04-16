#!/usr/bin/env python3
"""
S3 Bucket Audit Script
Checks all S3 buckets for public access settings, versioning status,
default encryption, and logging configuration.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from rich.console import Console
from rich.table import Table
from rich import box

console = Console()

# Findings that represent security risks
RISK_FLAGS = {"public_acl", "public_policy", "no_encryption", "no_versioning", "no_logging"}


def check_public_access(s3: Any, bucket: str) -> dict[str, bool]:
    """Return the four public-access-block settings for a bucket."""
    defaults = {
        "block_public_acls": False,
        "ignore_public_acls": False,
        "block_public_policy": False,
        "restrict_public_buckets": False,
    }
    try:
        resp = s3.get_public_access_block(Bucket=bucket)
        cfg = resp["PublicAccessBlockConfiguration"]
        return {
            "block_public_acls": cfg.get("BlockPublicAcls", False),
            "ignore_public_acls": cfg.get("IgnorePublicAcls", False),
            "block_public_policy": cfg.get("BlockPublicPolicy", False),
            "restrict_public_buckets": cfg.get("RestrictPublicBuckets", False),
        }
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
            return defaults
        raise


def check_versioning(s3: Any, bucket: str) -> str:
    """Return versioning status: Enabled, Suspended, or Disabled."""
    try:
        resp = s3.get_bucket_versioning(Bucket=bucket)
        return resp.get("Status", "Disabled")
    except ClientError:
        return "Unknown"


def check_encryption(s3: Any, bucket: str) -> str:
    """Return the default encryption algorithm or 'None'."""
    try:
        resp = s3.get_bucket_encryption(Bucket=bucket)
        rules = resp["ServerSideEncryptionConfiguration"]["Rules"]
        if rules:
            algo = rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
            return algo
        return "None"
    except ClientError as e:
        if e.response["Error"]["Code"] == "ServerSideEncryptionConfigurationNotFoundError":
            return "None"
        return "Unknown"


def check_logging(s3: Any, bucket: str) -> bool:
    """Return True if server access logging is enabled."""
    try:
        resp = s3.get_bucket_logging(Bucket=bucket)
        return bool(resp.get("LoggingEnabled"))
    except ClientError:
        return False


def get_bucket_region(s3: Any, bucket: str) -> str:
    """Return the region a bucket resides in."""
    try:
        resp = s3.get_bucket_location(Bucket=bucket)
        location = resp.get("LocationConstraint")
        return location or "us-east-1"
    except ClientError:
        return "unknown"


def audit_bucket(s3: Any, bucket_name: str) -> dict[str, Any]:
    """Run all checks on a single bucket and return a combined result record."""
    region = get_bucket_region(s3, bucket_name)
    public_cfg = check_public_access(s3, bucket_name)
    versioning = check_versioning(s3, bucket_name)
    encryption = check_encryption(s3, bucket_name)
    logging_enabled = check_logging(s3, bucket_name)

    public_acl = not (public_cfg["block_public_acls"] and public_cfg["ignore_public_acls"])
    public_policy = not (public_cfg["block_public_policy"] and public_cfg["restrict_public_buckets"])

    findings = []
    if public_acl:
        findings.append("PUBLIC_ACL")
    if public_policy:
        findings.append("PUBLIC_POLICY")
    if encryption == "None":
        findings.append("NO_ENCRYPTION")
    if versioning != "Enabled":
        findings.append("NO_VERSIONING")
    if not logging_enabled:
        findings.append("NO_LOGGING")

    risk = "HIGH" if (public_acl or public_policy or encryption == "None") else ("MEDIUM" if findings else "OK")

    return {
        "name": bucket_name,
        "region": region,
        "public_acl": public_acl,
        "public_policy": public_policy,
        "versioning": versioning,
        "encryption": encryption,
        "logging": logging_enabled,
        "findings": findings,
        "risk": risk,
    }


def print_audit_table(results: list[dict[str, Any]]) -> None:
    """Render audit results as a rich table."""
    risk_colors = {"HIGH": "red", "MEDIUM": "yellow", "OK": "green"}

    table = Table(
        title="S3 Bucket Security Audit",
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold cyan",
        title_style="bold white",
    )
    table.add_column("Bucket Name", min_width=28)
    table.add_column("Region", style="dim", no_wrap=True)
    table.add_column("Risk", justify="center", no_wrap=True)
    table.add_column("Public ACL", justify="center")
    table.add_column("Public Policy", justify="center")
    table.add_column("Versioning", justify="center")
    table.add_column("Encryption", no_wrap=True)
    table.add_column("Logging", justify="center")

    def yn(val: bool, invert: bool = False) -> str:
        ok = not val if invert else val
        return "[green]YES[/green]" if ok else "[red]NO[/red]"

    for r in sorted(results, key=lambda x: (x["risk"] != "HIGH", x["risk"] != "MEDIUM")):
        risk_color = risk_colors.get(r["risk"], "white")
        ver_color = "green" if r["versioning"] == "Enabled" else "red"
        enc_color = "green" if r["encryption"] not in ("None", "Unknown") else "red"

        table.add_row(
            r["name"],
            r["region"],
            f"[{risk_color}]{r['risk']}[/{risk_color}]",
            yn(r["public_acl"], invert=True),
            yn(r["public_policy"], invert=True),
            f"[{ver_color}]{r['versioning']}[/{ver_color}]",
            f"[{enc_color}]{r['encryption']}[/{enc_color}]",
            yn(r["logging"]),
        )

    console.print(table)

    high = sum(1 for r in results if r["risk"] == "HIGH")
    medium = sum(1 for r in results if r["risk"] == "MEDIUM")
    ok = sum(1 for r in results if r["risk"] == "OK")
    console.print(
        f"\n[red]HIGH: {high}[/red]  "
        f"[yellow]MEDIUM: {medium}[/yellow]  "
        f"[green]OK: {ok}[/green]  "
        f"Total: {len(results)}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit S3 buckets for public access, versioning, and encryption."
    )
    parser.add_argument("--profile", default=None, help="AWS CLI profile name")
    parser.add_argument(
        "--region",
        default=None,
        help="Filter buckets by region (default: all regions)",
    )
    parser.add_argument(
        "--risk",
        choices=["HIGH", "MEDIUM", "OK", "all"],
        default="all",
        help="Show only buckets with this risk level (default: all)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=10,
        help="Number of parallel workers for bucket scanning (default: 10)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        session = boto3.Session(profile_name=args.profile)
        s3 = session.client("s3")
    except Exception as e:
        console.print(f"[red]Failed to create AWS session: {e}[/red]")
        sys.exit(1)

    try:
        response = s3.list_buckets()
        buckets = response.get("Buckets", [])
    except (BotoCoreError, ClientError) as e:
        console.print(f"[red]Failed to list buckets: {e}[/red]")
        sys.exit(1)

    if not buckets:
        console.print("[yellow]No S3 buckets found in this account.[/yellow]")
        sys.exit(0)

    console.print(f"[cyan]Auditing [bold]{len(buckets)}[/bold] bucket(s) with {args.workers} workers...[/cyan]")

    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_to_bucket = {
            executor.submit(audit_bucket, s3, b["Name"]): b["Name"] for b in buckets
        }
        with console.status("[cyan]Scanning...[/cyan]"):
            for future in as_completed(future_to_bucket):
                try:
                    result = future.result()
                    if args.region and result["region"] != args.region:
                        continue
                    if args.risk != "all" and result["risk"] != args.risk:
                        continue
                    results.append(result)
                except Exception as e:
                    bucket_name = future_to_bucket[future]
                    console.print(f"[red]Error auditing {bucket_name}: {e}[/red]")

    if not results:
        console.print("[green]No buckets matched the filter criteria.[/green]")
        sys.exit(0)

    print_audit_table(results)
    sys.exit(0)


if __name__ == "__main__":
    main()
