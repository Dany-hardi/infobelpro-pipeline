"""CLI interface for the InfobelPro enrichment pipeline."""

import typer
from rich.console import Console
from pathlib import Path

from pipeline.database import ClickHouseDB
from pipeline.pipeline import EnrichmentPipeline

app = typer.Typer(
    name="infobelpro-pipeline",
    help="Belgian company enrichment pipeline using Overture Maps data",
)

console = Console()


@app.command()
def run(
    limit: int = typer.Option(None, "--limit", "-l", help="Limit number of companies to process"),
    host: str = typer.Option("localhost", "--host", help="ClickHouse host"),
    port: int = typer.Option(8123, "--port", help="ClickHouse port"),
):
    """Run the full enrichment pipeline."""
    
    # Initialize database connection
    db = ClickHouseDB(host=host, port=port)
    
    # Create and run pipeline
    pipeline = EnrichmentPipeline(db)
    
    try:
        pipeline.run_full_pipeline(limit=limit)
    finally:
        db.close()


@app.command()
def stats(
    host: str = typer.Option("localhost", "--host", help="ClickHouse host"),
    port: int = typer.Option(8123, "--port", help="ClickHouse port"),
):
    """Print match statistics from existing results."""
    
    db = ClickHouseDB(host=host, port=port)
    pipeline = EnrichmentPipeline(db)
    
    try:
        pipeline.print_statistics()
    finally:
        db.close()


@app.command()
def query(
    sql: str = typer.Argument(..., help="SQL query to execute"),
    host: str = typer.Option("localhost", "--host", help="ClickHouse host"),
    port: int = typer.Option(8123, "--port", help="ClickHouse port"),
):
    """Execute a custom SQL query."""
    
    db = ClickHouseDB(host=host, port=port)
    
    try:
        result = db.query_df(sql)
        console.print(result)
    finally:
        db.close()


if __name__ == "__main__":
    app()
