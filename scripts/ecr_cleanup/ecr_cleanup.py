#!/usr/bin/env python3
"""
ECR Cleanup Script
Deletes untagged (digest-only) images from ECR repositories that are older than N days.
Supports --dry-run to preview changes without deleting anything.
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from rich.console import Console
from rich.table import Table
from rich import box

console = Console()


def get_repositories(ecr: Any, repo_filter: str | None) -> list[dict[str, Any]]:
    """Return all ECR repositories, optionally filtered by name prefix."""
    repos: list[dict[str, Any]] = []
    try:
        paginator = ecr.get_paginator("describe_repositories")
        for page in paginator.paginate():
            for repo in page["repositories"]:
                if repo_filter and not repo["repositoryName"].startswith(repo_filter):
                    continue
                repos.append(repo)
    except ClientError as e:
        console.print(f"[red]Failed to list repositories: {e}[/red]")
        sys.exit(1)
    return repos


def get_untagged_images(ecr: Any, repo_name: str, max_age_days: int) -> list[dict[str, Any]]:
    """Return untagged images in a repository that are older than max_age_days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    stale: list[dict[str, Any]] = []

    try:
        paginator = ecr.get_paginator("describe_images")
        for page in paginator.paginate(
            repositoryName=repo_name,
            filter={"tagStatus": "UNTAGGED"},
        ):
            for image in page["imageDetails"]:
                pushed_at = image.get("imagePushedAt")
                if pushed_at and pushed_at < cutoff:
                    stale.append(
                        {
                            "repo": repo_name,
                            "digest": image["imageDigest"],
                            "size_mb": round(image.get("imageSizeInBytes", 0) / 1_048_576, 2),
                            "pushed_at": pushed_at,
                        }
                    )
    except ClientError as e:
        console.print(f"[yellow]  Could not scan {repo_name}: {e}[/yellow]")

    return stale


def delete_images(ecr: Any, images: list[dict[str, Any]], dry_run: bool) -> tuple[int, float]:
    """
    Delete images grouped by repository.
    Returns (deleted_count, freed_mb).
    """
    by_repo: dict[str, list[dict[str, Any]]] = {}
    for img in images:
        by_repo.setdefault(img["repo"], []).append(img)

    deleted = 0
    freed_mb = 0.0

    for repo_name, repo_images in by_repo.items():
        image_ids = [{"imageDigest": img["digest"]} for img in repo_images]

        if dry_run:
            console.print(
                f"[yellow][DRY-RUN][/yellow] Would delete {len(image_ids)} image(s) from [bold]{repo_name}[/bold]"
            )
            deleted += len(image_ids)
            freed_mb += sum(img["size_mb"] for img in repo_images)
            continue

        # ECR delete API accepts up to 100 image IDs per call
        chunk_size = 100
        for i in range(0, len(image_ids), chunk_size):
            chunk = image_ids[i : i + chunk_size]
            try:
                response = ecr.batch_delete_image(repositoryName=repo_name, imageIds=chunk)
                n_deleted = len(response.get("imageIds", []))
                deleted += n_deleted
                freed_mb += sum(img["size_mb"] for img in repo_images[i : i + chunk_size])

                if response.get("failures"):
                    for failure in response["failures"]:
                        console.print(
                            f"[red]  Failed to delete {failure['imageId'].get('imageDigest', '?')}: "
                            f"{failure['failureReason']}[/red]"
                        )

                console.print(
                    f"[green]  Deleted {n_deleted} image(s) from [bold]{repo_name}[/bold][/green]"
                )
            except ClientError as e:
                console.print(f"[red]  Error deleting from {repo_name}: {e}[/red]")

    return deleted, freed_mb


def print_preview_table(images: list[dict[str, Any]]) -> None:
    """Show a table of images that will be / were deleted."""
    table = Table(
        title="Stale Untagged ECR Images",
        box=box.ROUNDED,
        header_style="bold cyan",
        title_style="bold white",
    )
    table.add_column("Repository")
    table.add_column("Digest (short)", no_wrap=True)
    table.add_column("Size (MB)", justify="right")
    table.add_column("Pushed At", no_wrap=True)
    table.add_column("Age")

    now = datetime.now(timezone.utc)
    for img in images:
        age_days = (now - img["pushed_at"]).days
        table.add_row(
            img["repo"],
            img["digest"][:19] + "...",
            str(img["size_mb"]),
            img["pushed_at"].strftime("%Y-%m-%d %H:%M"),
            f"{age_days}d",
        )

    console.print(table)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Delete untagged ECR images older than N days."
    )
    parser.add_argument("--region", default="us-east-1", help="AWS region (default: us-east-1)")
    parser.add_argument("--profile", default=None, help="AWS CLI profile name")
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Delete untagged images older than this many days (default: 30)",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Repository name prefix filter (default: all repositories)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview deletions without actually removing images",
    )
    parser.add_argument(
        "--no-confirm",
        action="store_true",
        help="Skip confirmation prompt (useful for CI/CD)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        session = boto3.Session(profile_name=args.profile)
        ecr = session.client("ecr", region_name=args.region)
    except Exception as e:
        console.print(f"[red]Failed to create AWS session: {e}[/red]")
        sys.exit(1)

    console.print(f"[cyan]Scanning ECR in [bold]{args.region}[/bold] for untagged images older than {args.days} days...[/cyan]")

    repos = get_repositories(ecr, args.repo)
    if not repos:
        console.print("[yellow]No repositories found.[/yellow]")
        sys.exit(0)

    console.print(f"Found [bold]{len(repos)}[/bold] repository/repositories to scan.")

    all_stale: list[dict[str, Any]] = []
    with console.status("[cyan]Scanning images...[/cyan]"):
        for repo in repos:
            stale = get_untagged_images(ecr, repo["repositoryName"], args.days)
            all_stale.extend(stale)

    if not all_stale:
        console.print(f"[green]No untagged images older than {args.days} days found.[/green]")
        sys.exit(0)

    total_mb = sum(img["size_mb"] for img in all_stale)
    print_preview_table(all_stale)
    console.print(
        f"\n[bold]{len(all_stale)}[/bold] image(s) to delete, "
        f"[bold]{total_mb:.1f} MB[/bold] reclaimable."
    )

    if args.dry_run:
        console.print("\n[yellow][DRY-RUN] No images deleted. Remove --dry-run to apply.[/yellow]")
        sys.exit(0)

    if not args.no_confirm:
        try:
            answer = input("\nProceed with deletion? [y/N] ").strip().lower()
        except KeyboardInterrupt:
            console.print("\n[yellow]Aborted.[/yellow]")
            sys.exit(0)
        if answer != "y":
            console.print("[yellow]Aborted.[/yellow]")
            sys.exit(0)

    deleted, freed = delete_images(ecr, all_stale, dry_run=False)
    console.print(
        f"\n[green]Done.[/green] Deleted [bold]{deleted}[/bold] image(s), freed [bold]{freed:.1f} MB[/bold]."
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
