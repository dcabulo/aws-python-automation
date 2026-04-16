#!/usr/bin/env python3
"""
CloudWatch Alerts Script
Lists all CloudWatch alarms currently in ALARM state across one or all AWS regions.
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

console = Console()

STATE_COLORS = {
    "ALARM": "red",
    "OK": "green",
    "INSUFFICIENT_DATA": "yellow",
}


def get_regions(session: boto3.Session, region: str) -> list[str]:
    """Return list of regions to scan."""
    if region != "all":
        return [region]
    try:
        ec2 = session.client("ec2", region_name="us-east-1")
        response = ec2.describe_regions(
            Filters=[{"Name": "opt-in-status", "Values": ["opt-in-not-required", "opted-in"]}]
        )
        return [r["RegionName"] for r in response["Regions"]]
    except (BotoCoreError, ClientError) as e:
        console.print(f"[red]Failed to fetch regions: {e}[/red]")
        sys.exit(1)


def fetch_alarms(
    session: boto3.Session,
    region: str,
    state_filter: list[str],
    name_prefix: str | None,
) -> list[dict[str, Any]]:
    """Fetch CloudWatch metric alarms from a single region."""
    cw = session.client("cloudwatch", region_name=region)
    alarms: list[dict[str, Any]] = []

    kwargs: dict[str, Any] = {"StateValue": state_filter[0]} if len(state_filter) == 1 else {}
    if name_prefix:
        kwargs["AlarmNamePrefix"] = name_prefix

    try:
        paginator = cw.get_paginator("describe_alarms")
        for page in paginator.paginate(AlarmTypes=["MetricAlarm"], **kwargs):
            for alarm in page.get("MetricAlarms", []):
                # Apply multi-state filter manually when fetching all states
                if len(state_filter) > 1 and alarm["StateValue"] not in state_filter:
                    continue

                state_updated = alarm.get("StateUpdatedTimestamp")
                age_minutes: int | None = None
                if state_updated:
                    delta = datetime.now(timezone.utc) - state_updated
                    age_minutes = int(delta.total_seconds() / 60)

                alarms.append(
                    {
                        "region": region,
                        "name": alarm["AlarmName"],
                        "state": alarm["StateValue"],
                        "metric": alarm.get("MetricName", "-"),
                        "namespace": alarm.get("Namespace", "-"),
                        "threshold": alarm.get("Threshold"),
                        "comparison": alarm.get("ComparisonOperator", "-"),
                        "state_reason": alarm.get("StateReason", "-")[:80],
                        "state_updated": state_updated,
                        "age_minutes": age_minutes,
                        "actions_enabled": alarm.get("ActionsEnabled", False),
                    }
                )
    except ClientError as e:
        if e.response["Error"]["Code"] == "AuthFailure":
            console.print(f"[yellow]  Skipping {region}: auth failure[/yellow]")
        else:
            console.print(f"[red]  Error in {region}: {e}[/red]")

    return alarms


def format_age(minutes: int | None) -> str:
    """Convert minutes into a human-readable age string."""
    if minutes is None:
        return "-"
    if minutes < 60:
        return f"{minutes}m"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h {minutes % 60}m"
    days = hours // 24
    return f"{days}d {hours % 24}h"


def print_alarms_table(alarms: list[dict[str, Any]], show_all: bool) -> None:
    """Render alarms as a rich table."""
    title = "CloudWatch Alarms" if show_all else "CloudWatch Alarms — [bold red]ALARM STATE[/bold red]"

    table = Table(
        title=title,
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold cyan",
        title_style="bold white",
    )
    table.add_column("Region", style="dim", no_wrap=True)
    table.add_column("Alarm Name", min_width=25)
    table.add_column("State", no_wrap=True)
    table.add_column("Metric / Namespace")
    table.add_column("Threshold", justify="right")
    table.add_column("In State For", no_wrap=True)
    table.add_column("Actions", justify="center")

    for alarm in sorted(alarms, key=lambda a: (a["state"] != "ALARM", a["region"])):
        state = alarm["state"]
        color = STATE_COLORS.get(state, "white")
        threshold = f"{alarm['threshold']:.2f}" if alarm["threshold"] is not None else "-"
        metric_ns = f"{alarm['metric']} / {alarm['namespace']}"

        table.add_row(
            alarm["region"],
            alarm["name"],
            f"[{color}]{state}[/{color}]",
            metric_ns,
            threshold,
            format_age(alarm["age_minutes"]),
            "[green]ON[/green]" if alarm["actions_enabled"] else "[red]OFF[/red]",
        )

    console.print(table)

    in_alarm = sum(1 for a in alarms if a["state"] == "ALARM")
    ok = sum(1 for a in alarms if a["state"] == "OK")
    insufficient = sum(1 for a in alarms if a["state"] == "INSUFFICIENT_DATA")

    console.print(
        f"\n[red]ALARM: {in_alarm}[/red]  "
        f"[green]OK: {ok}[/green]  "
        f"[yellow]INSUFFICIENT_DATA: {insufficient}[/yellow]  "
        f"Total: {len(alarms)}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="List CloudWatch alarms in ALARM state across AWS regions."
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region to query, or 'all' to scan every region (default: us-east-1)",
    )
    parser.add_argument("--profile", default=None, help="AWS CLI profile name")
    parser.add_argument(
        "--state",
        choices=["ALARM", "OK", "INSUFFICIENT_DATA", "all"],
        default="ALARM",
        help="Filter by alarm state (default: ALARM)",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Filter alarms by name prefix",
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
    state_filter = (
        ["ALARM", "OK", "INSUFFICIENT_DATA"] if args.state == "all" else [args.state]
    )

    all_alarms: list[dict[str, Any]] = []

    with console.status(f"[cyan]Scanning {len(regions)} region(s)...[/cyan]"):
        for region in regions:
            region_alarms = fetch_alarms(session, region, state_filter, args.prefix)
            all_alarms.extend(region_alarms)

    if not all_alarms:
        console.print(f"[green]No alarms in [{args.state}] state found.[/green]")
        sys.exit(0)

    print_alarms_table(all_alarms, show_all=(args.state == "all"))
    sys.exit(0)


if __name__ == "__main__":
    main()
