#!/usr/bin/env python3
"""
EC2 Inventory Script
Lists all EC2 instances across one or all AWS regions, showing state,
instance type, tags, and other key metadata.
"""

import argparse
import sys
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from rich.console import Console
from rich.table import Table
from rich import box
import csv
import json

console = Console()


def get_regions(session: boto3.Session, region: str) -> list[str]:
    """Return list of regions to scan. Uses 'all' keyword to fetch every enabled region."""
    if region != "all":
        return [region]
    try:
        ec2 = session.client("ec2", region_name="us-east-1")
        response = ec2.describe_regions(Filters=[{"Name": "opt-in-status", "Values": ["opt-in-not-required", "opted-in"]}])
        return [r["RegionName"] for r in response["Regions"]]
    except (BotoCoreError, ClientError) as e:
        console.print(f"[red]Failed to fetch regions: {e}[/red]")
        sys.exit(1)


def get_tag(tags: list[dict], key: str, default: str = "-") -> str:
    """Extract a tag value by key from an EC2 tags list."""
    if not tags:
        return default
    for tag in tags:
        if tag["Key"] == key:
            return tag["Value"]
    return default


def format_launch_time(launch_time: datetime) -> str:
    """Return a human-friendly string showing how long ago an instance launched."""
    if not launch_time:
        return "-"
    now = datetime.now(timezone.utc)
    delta = now - launch_time
    days = delta.days
    if days == 0:
        hours = delta.seconds // 3600
        return f"{hours}h ago"
    return f"{days}d ago"


def fetch_instances(session: boto3.Session, region: str) -> list[dict[str, Any]]:
    """Fetch all EC2 instances in a single region and return normalised records."""
    ec2 = session.client("ec2", region_name=region)
    instances: list[dict[str, Any]] = []

    try:
        paginator = ec2.get_paginator("describe_instances")
        for page in paginator.paginate():
            for reservation in page["Reservations"]:
                for inst in reservation["Instances"]:
                    tags = inst.get("Tags", [])
                    instances.append(
                        {
                            "region": region,
                            "instance_id": inst["InstanceId"],
                            "name": get_tag(tags, "Name"),
                            "state": inst["State"]["Name"],
                            "instance_type": inst["InstanceType"],
                            "platform": inst.get("Platform", "linux"),
                            "private_ip": inst.get("PrivateIpAddress", "-"),
                            "public_ip": inst.get("PublicIpAddress", "-"),
                            "launch_time": inst.get("LaunchTime"),
                            "environment": get_tag(tags, "Environment"),
                            "owner": get_tag(tags, "Owner"),
                            "ami_id": inst["ImageId"],
                            "az": inst["Placement"]["AvailabilityZone"],
                        }
                    )
    except ClientError as e:
        if e.response["Error"]["Code"] == "AuthFailure":
            console.print(f"[yellow]  Skipping {region}: auth failure (region may not be enabled)[/yellow]")
        else:
            console.print(f"[red]  Error in {region}: {e}[/red]")

    return instances


def print_table(instances: list[dict[str, Any]]) -> None:
    """Render the instance inventory as a rich table to stdout."""
    state_colors = {
        "running": "green",
        "stopped": "red",
        "stopping": "yellow",
        "pending": "cyan",
        "terminated": "dim",
    }

    table = Table(
        title="EC2 Instance Inventory",
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold cyan",
        title_style="bold white",
    )

    table.add_column("Region", style="dim", no_wrap=True)
    table.add_column("Instance ID", no_wrap=True)
    table.add_column("Name")
    table.add_column("State", no_wrap=True)
    table.add_column("Type", no_wrap=True)
    table.add_column("Private IP", no_wrap=True)
    table.add_column("Public IP", no_wrap=True)
    table.add_column("Environment")
    table.add_column("Launched", no_wrap=True)

    for inst in instances:
        state = inst["state"]
        color = state_colors.get(state, "white")
        table.add_row(
            inst["region"],
            inst["instance_id"],
            inst["name"],
            f"[{color}]{state}[/{color}]",
            inst["instance_type"],
            inst["private_ip"],
            inst["public_ip"],
            inst["environment"],
            format_launch_time(inst["launch_time"]),
        )

    console.print(table)

    total = len(instances)
    running = sum(1 for i in instances if i["state"] == "running")
    stopped = sum(1 for i in instances if i["state"] == "stopped")
    console.print(
        f"\n[bold]Total:[/bold] {total}  "
        f"[green]Running: {running}[/green]  "
        f"[red]Stopped: {stopped}[/red]"
    )


def export_csv(instances: list[dict[str, Any]], path: str) -> None:
    """Write inventory to a CSV file."""
    if not instances:
        return
    fieldnames = [k for k in instances[0].keys() if k != "launch_time"]
    fieldnames.append("launch_time")

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for inst in instances:
            row = {**inst}
            row["launch_time"] = inst["launch_time"].isoformat() if inst["launch_time"] else ""
            writer.writerow(row)

    console.print(f"[green]CSV saved:[/green] {path}")


def export_json(instances: list[dict[str, Any]], path: str) -> None:
    """Write inventory to a JSON file."""
    serialisable = []
    for inst in instances:
        row = {**inst}
        row["launch_time"] = inst["launch_time"].isoformat() if inst["launch_time"] else None
        serialisable.append(row)

    with open(path, "w") as f:
        json.dump(serialisable, f, indent=2)

    console.print(f"[green]JSON saved:[/green] {path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="List EC2 instances across AWS regions with state, type, and tags."
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region to query, or 'all' to scan every enabled region (default: us-east-1)",
    )
    parser.add_argument("--profile", default=None, help="AWS CLI profile name")
    parser.add_argument(
        "--output",
        choices=["table", "csv", "json"],
        default="table",
        help="Output format (default: table)",
    )
    parser.add_argument(
        "--out-file",
        default=None,
        help="File path for csv/json output (default: ec2_inventory_<timestamp>.{csv,json})",
    )
    parser.add_argument(
        "--state",
        choices=["running", "stopped", "all"],
        default="all",
        help="Filter by instance state (default: all)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        session = boto3.Session(profile_name=args.profile)
    except Exception as e:
        console.print(f"[red]Failed to create AWS session: {e}[/red]")
        sys.exit(1)

    regions = get_regions(session, args.region)
    all_instances: list[dict[str, Any]] = []

    with console.status(f"[cyan]Scanning {len(regions)} region(s)...[/cyan]"):
        for region in regions:
            instances = fetch_instances(session, region)
            all_instances.extend(instances)

    if args.state != "all":
        all_instances = [i for i in all_instances if i["state"] == args.state]

    if not all_instances:
        console.print("[yellow]No instances found matching the criteria.[/yellow]")
        sys.exit(0)

    if args.output == "table":
        print_table(all_instances)
    elif args.output == "csv":
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = args.out_file or f"ec2_inventory_{timestamp}.csv"
        print_table(all_instances)
        export_csv(all_instances, path)
    elif args.output == "json":
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = args.out_file or f"ec2_inventory_{timestamp}.json"
        export_json(all_instances, path)

    sys.exit(0)


if __name__ == "__main__":
    main()
