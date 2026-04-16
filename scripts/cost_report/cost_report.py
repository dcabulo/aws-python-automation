#!/usr/bin/env python3
"""
AWS Cost Report Script
Pulls Cost Explorer data for a given date range, breaks down spend by service,
and outputs a rich console summary plus optional CSV export.
"""

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box

console = Console()

GRANULARITY_CHOICES = ["DAILY", "MONTHLY"]


def date_range(period: str, start: str | None, end: str | None) -> tuple[str, str]:
    """
    Resolve start/end dates.
    period shortcuts: 'last7', 'last30', 'mtd', 'last-month', or use --start/--end.
    """
    today = date.today()

    if start and end:
        return start, end

    shortcuts: dict[str, tuple[date, date]] = {
        "last7": (today - timedelta(days=7), today),
        "last30": (today - timedelta(days=30), today),
        "mtd": (today.replace(day=1), today),
        "last-month": (
            (today.replace(day=1) - timedelta(days=1)).replace(day=1),
            today.replace(day=1),
        ),
    }

    if period not in shortcuts:
        console.print(f"[red]Unknown period '{period}'. Choose: {list(shortcuts)}[/red]")
        sys.exit(1)

    s, e = shortcuts[period]
    return s.isoformat(), e.isoformat()


def fetch_cost_by_service(
    client: Any,
    start: str,
    end: str,
    granularity: str,
    group_by: str,
) -> list[dict[str, Any]]:
    """Query Cost Explorer and return a flat list of cost records."""
    group_dimensions = {
        "service": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        "account": [{"Type": "DIMENSION", "Key": "LINKED_ACCOUNT"}],
        "region": [{"Type": "DIMENSION", "Key": "REGION"}],
        "tag": [],  # handled separately
    }

    groups = group_dimensions.get(group_by, group_dimensions["service"])

    kwargs: dict[str, Any] = {
        "TimePeriod": {"Start": start, "End": end},
        "Granularity": granularity,
        "Metrics": ["UnblendedCost", "UsageQuantity"],
        "GroupBy": groups,
    }

    records: list[dict[str, Any]] = []

    try:
        paginator = client.get_paginator("get_cost_and_usage")
        for page in paginator.paginate(**kwargs):
            for result in page["ResultsByTime"]:
                period_start = result["TimePeriod"]["Start"]
                period_end = result["TimePeriod"]["End"]

                if result.get("Groups"):
                    for group in result["Groups"]:
                        key = group["Keys"][0] if group["Keys"] else "Unknown"
                        cost = float(group["Metrics"]["UnblendedCost"]["Amount"])
                        unit = group["Metrics"]["UnblendedCost"]["Unit"]
                        records.append(
                            {
                                "period_start": period_start,
                                "period_end": period_end,
                                "group": key,
                                "cost": cost,
                                "currency": unit,
                            }
                        )
                else:
                    total_cost = float(result["Total"]["UnblendedCost"]["Amount"])
                    unit = result["Total"]["UnblendedCost"]["Unit"]
                    records.append(
                        {
                            "period_start": period_start,
                            "period_end": period_end,
                            "group": "Total",
                            "cost": total_cost,
                            "currency": unit,
                        }
                    )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "DataUnavailableException":
            console.print("[yellow]Cost Explorer data not yet available for this period.[/yellow]")
        else:
            console.print(f"[red]Cost Explorer error: {e}[/red]")
            sys.exit(1)

    return records


def aggregate_by_group(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sum costs per group across all time periods."""
    totals: dict[str, float] = {}
    currency = "USD"

    for r in records:
        currency = r["currency"]
        totals[r["group"]] = totals.get(r["group"], 0.0) + r["cost"]

    result = [{"group": k, "cost": v, "currency": currency} for k, v in totals.items()]
    return sorted(result, key=lambda x: x["cost"], reverse=True)


def cost_bar(cost: float, max_cost: float, width: int = 20) -> str:
    """Return a simple ASCII bar proportional to cost."""
    if max_cost == 0:
        return " " * width
    filled = int((cost / max_cost) * width)
    return "█" * filled + "░" * (width - filled)


def print_summary(
    aggregated: list[dict[str, Any]],
    start: str,
    end: str,
    group_by: str,
) -> None:
    """Print a rich summary table with cost breakdown."""
    grand_total = sum(r["cost"] for r in aggregated)
    currency = aggregated[0]["currency"] if aggregated else "USD"
    max_cost = aggregated[0]["cost"] if aggregated else 1

    table = Table(
        title=f"AWS Cost Report  [{start} → {end}]",
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold cyan",
        title_style="bold white",
    )
    table.add_column(group_by.title(), min_width=30)
    table.add_column(f"Cost ({currency})", justify="right", no_wrap=True)
    table.add_column("% of Total", justify="right", no_wrap=True)
    table.add_column("Bar", min_width=22)

    for row in aggregated:
        cost = row["cost"]
        pct = (cost / grand_total * 100) if grand_total else 0
        color = "green" if cost < 10 else ("yellow" if cost < 100 else "red")
        table.add_row(
            row["group"],
            f"[{color}]{cost:>10.4f}[/{color}]",
            f"{pct:5.1f}%",
            f"[cyan]{cost_bar(cost, max_cost)}[/cyan]",
        )

    console.print(table)
    console.print(
        Panel(
            f"[bold white]Grand Total:[/bold white]  [bold green]{grand_total:,.4f} {currency}[/bold green]",
            expand=False,
        )
    )


def export_csv(records: list[dict[str, Any]], path: str) -> None:
    """Write raw cost records to CSV."""
    if not records:
        return
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    console.print(f"[green]CSV saved:[/green] {path}")


def export_json(records: list[dict[str, Any]], path: str) -> None:
    """Write raw cost records to JSON."""
    with open(path, "w") as f:
        json.dump(records, f, indent=2)
    console.print(f"[green]JSON saved:[/green] {path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pull AWS Cost Explorer data and generate a cost breakdown report."
    )
    parser.add_argument("--profile", default=None, help="AWS CLI profile name")
    parser.add_argument(
        "--period",
        default="last30",
        choices=["last7", "last30", "mtd", "last-month"],
        help="Predefined date range shortcut (default: last30)",
    )
    parser.add_argument("--start", default=None, help="Custom start date YYYY-MM-DD (overrides --period)")
    parser.add_argument("--end", default=None, help="Custom end date YYYY-MM-DD (overrides --period)")
    parser.add_argument(
        "--granularity",
        default="MONTHLY",
        choices=GRANULARITY_CHOICES,
        help="Cost granularity (default: MONTHLY)",
    )
    parser.add_argument(
        "--group-by",
        default="service",
        choices=["service", "account", "region"],
        help="Dimension to group costs by (default: service)",
    )
    parser.add_argument(
        "--output",
        choices=["table", "csv", "json"],
        default="table",
        help="Output format (default: table)",
    )
    parser.add_argument("--out-file", default=None, help="Output file path for csv/json")
    parser.add_argument(
        "--min-cost",
        type=float,
        default=0.0,
        help="Exclude services below this cost threshold (default: 0.0)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        session = boto3.Session(profile_name=args.profile)
        # Cost Explorer is a global service; endpoint is always us-east-1
        ce_client = session.client("ce", region_name="us-east-1")
    except Exception as e:
        console.print(f"[red]Failed to create AWS session: {e}[/red]")
        sys.exit(1)

    start, end = date_range(args.period, args.start, args.end)
    console.print(f"[cyan]Fetching cost data from [bold]{start}[/bold] to [bold]{end}[/bold]...[/cyan]")

    try:
        records = fetch_cost_by_service(ce_client, start, end, args.granularity, args.group_by)
    except (BotoCoreError, ClientError) as e:
        console.print(f"[red]Error fetching cost data: {e}[/red]")
        sys.exit(1)

    if not records:
        console.print("[yellow]No cost data returned for this period.[/yellow]")
        sys.exit(0)

    aggregated = aggregate_by_group(records)

    if args.min_cost > 0:
        aggregated = [r for r in aggregated if r["cost"] >= args.min_cost]
        records = [r for r in records if r["cost"] >= args.min_cost]

    if not aggregated:
        console.print(f"[yellow]No services above ${args.min_cost:.2f} threshold.[/yellow]")
        sys.exit(0)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if args.output in ("table", "csv"):
        print_summary(aggregated, start, end, args.group_by)

    if args.output == "csv":
        path = args.out_file or f"cost_report_{timestamp}.csv"
        export_csv(records, path)
    elif args.output == "json":
        path = args.out_file or f"cost_report_{timestamp}.json"
        export_json(records, path)

    sys.exit(0)


if __name__ == "__main__":
    main()
