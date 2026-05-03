"""Main pipeline orchestration.

Coordinates the full enrichment workflow:
1. Load companies into ClickHouse
2. Load Overture data
3. Match companies to Overture records
4. Write enriched results back to ClickHouse
"""

from pathlib import Path
from typing import List
import polars as pl
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.table import Table

from .database import ClickHouseDB
from .matcher import CompanyMatcher, MatchResult
from .address_parser import AddressParser

console = Console()


class EnrichmentPipeline:
    """Main enrichment pipeline orchestrator."""
    
    def __init__(self, db: ClickHouseDB):
        self.db = db
        self.parser = AddressParser()
    
    def load_data(self):
        """Load all data into ClickHouse."""
        console.print("\n[bold]STEP 1: Loading data into ClickHouse[/bold]\n")
        
        # Load companies
        companies_path = Path("data/infobelpro_firms_mons.parquet")
        if not companies_path.exists():
            raise FileNotFoundError(f"Companies file not found: {companies_path}")
        
        self.db.load_companies(companies_path)
        
        # Load Overture data
        overture_dir = Path("data/overture")
        if not overture_dir.exists():
            raise FileNotFoundError(
                f"Overture data not found. Run 'python scripts/download_overture.py' first."
            )
        
        places_path = overture_dir / "places.parquet"
        addresses_path = overture_dir / "addresses.parquet"
        buildings_path = overture_dir / "buildings.parquet"
        
        if places_path.exists():
            self.db.load_overture_places(places_path)
        else:
            console.print("[yellow]⚠[/yellow] Places file not found, skipping")
        
        if addresses_path.exists():
            self.db.load_overture_addresses(addresses_path)
        else:
            console.print("[yellow]⚠[/yellow] Addresses file not found, skipping")
        
        if buildings_path.exists():
            self.db.load_overture_buildings(buildings_path)
        else:
            console.print("[yellow]⚠[/yellow] Buildings file not found, skipping")
        
        console.print("\n[green]✓[/green] Data loading complete\n")
    
    def run_matching(self, limit: int = None):
        """Run the matching process."""
        console.print("\n[bold]STEP 2: Matching companies to Overture data[/bold]\n")
        
        # Load companies from ClickHouse
        query = "SELECT * FROM companies"
        if limit:
            query += f" LIMIT {limit}"
        
        console.print("[cyan]Loading companies from ClickHouse...[/cyan]")
        companies_df = self.db.query_df(query)
        total_companies = len(companies_df)
        console.print(f"[green]✓[/green] Loaded {total_companies:,} companies\n")
        
        # Load Overture places
        console.print("[cyan]Loading Overture places...[/cyan]")
        places_df = self.db.query_df("SELECT * FROM overture_places")
        console.print(f"[green]✓[/green] Loaded {len(places_df):,} places\n")
        
        # Load Overture addresses
        console.print("[cyan]Loading Overture addresses...[/cyan]")
        addresses_df = self.db.query_df("SELECT * FROM overture_addresses")
        console.print(f"[green]✓[/green] Loaded {len(addresses_df):,} addresses\n")
        
        # Initialize matcher
        matcher = CompanyMatcher(
            overture_places=places_df,
            overture_addresses=addresses_df,
        )
        
        # Process matches with progress bar
        results: List[MatchResult] = []
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console,
        ) as progress:
            task = progress.add_task(
                "[cyan]Matching companies...", total=total_companies
            )
            
            for row in companies_df.iter_rows(named=True):
                result = matcher.match_company(
                    company_id=row["company_id"],
                    company_name=row["company_name"],
                    address=row["address"],
                    trade_name=row.get("trade_name"),
                )
                results.append(result)
                progress.advance(task)
        
        console.print(f"\n[green]✓[/green] Matched {total_companies:,} companies\n")
        
        # Convert results to DataFrame
        results_data = []
        for r in results:
            # Get original company data
            company = companies_df.filter(
                pl.col("company_id") == r.company_id
            )[0]
            
            results_data.append({
                "company_id": r.company_id,
                "company_name": company["company_name"][0],
                "original_address": company["address"][0],
                "match_type": r.match_type.value,
                "match_confidence": r.match_confidence,
                "matched_overture_place_id": r.matched_place_id,
                "matched_overture_address_id": r.matched_address_id,
                "matched_building_id": None,  # TODO: implement building matching
                "latitude": r.latitude,
                "longitude": r.longitude,
                "match_method": r.match_method,
                "match_score": r.match_score,
                "match_notes": r.match_notes,
            })
        
        results_df = pl.DataFrame(results_data)
        
        # Write results to ClickHouse
        console.print("[cyan]Writing results to ClickHouse...[/cyan]")
        self.db.insert_dataframe("enriched_companies", results_df)
        
        console.print("\n[green]✓[/green] Matching complete\n")
        
        return results_df
    
    def print_statistics(self):
        """Print match statistics."""
        console.print("\n[bold]STEP 3: Match Statistics[/bold]\n")
        
        # Get statistics from ClickHouse
        stats_df = self.db.get_match_statistics()
        
        # Create rich table
        table = Table(title="Match Results by Type")
        table.add_column("Match Type", style="cyan", no_wrap=True)
        table.add_column("Count", justify="right", style="magenta")
        table.add_column("Percentage", justify="right", style="yellow")
        table.add_column("Avg Confidence", justify="right", style="green")
        
        for row in stats_df.iter_rows(named=True):
            table.add_row(
                row["match_type"],
                f"{row['count']:,}",
                f"{row['percentage']:.1f}%",
                f"{row['avg_confidence']:.4f}",
            )
        
        console.print(table)
        
        # Get method statistics
        methods_df = self.db.get_match_methods()
        
        if len(methods_df) > 0:
            console.print("\n")
            table2 = Table(title="Match Results by Method")
            table2.add_column("Method", style="cyan")
            table2.add_column("Type", style="yellow")
            table2.add_column("Count", justify="right", style="magenta")
            
            for row in methods_df.iter_rows(named=True):
                table2.add_row(
                    row["match_method"],
                    row["match_type"],
                    f"{row['count']:,}",
                )
            
            console.print(table2)
        
        console.print()
    
    def run_full_pipeline(self, limit: int = None):
        """Run the complete pipeline."""
        console.print("\n[bold green]InfobelPro Enrichment Pipeline[/bold green]")
        console.print("=" * 60 + "\n")
        
        try:
            # Step 1: Load data
            self.load_data()
            
            # Step 2: Run matching
            self.run_matching(limit=limit)
            
            # Step 3: Print statistics
            self.print_statistics()
            
            console.print("[bold green]✓ Pipeline completed successfully![/bold green]\n")
            
            # Print query examples
            self._print_query_examples()
            
        except Exception as e:
            console.print(f"\n[bold red]✗ Pipeline failed: {e}[/bold red]\n")
            raise
    
    def _print_query_examples(self):
        """Print example queries for exploring the data."""
        console.print("[bold]Example Queries:[/bold]\n")
        
        queries = [
            (
                "View all matches with HIGH confidence",
                "SELECT * FROM enriched_companies WHERE match_type = 'HIGH' LIMIT 10;"
            ),
            (
                "View match statistics",
                "SELECT * FROM match_statistics;"
            ),
            (
                "Get all companies with coordinates",
                "SELECT * FROM matched_companies_with_coords LIMIT 10;"
            ),
            (
                "Count unmatched companies by city",
                """
                SELECT parsed_city, count() as unmatched_count
                FROM companies c
                LEFT JOIN enriched_companies e ON c.company_id = e.company_id
                WHERE e.match_type = 'NO_MATCH'
                GROUP BY parsed_city
                ORDER BY unmatched_count DESC;
                """
            ),
        ]
        
        for description, query in queries:
            console.print(f"[cyan]{description}:[/cyan]")
            console.print(f"  {query.strip()}\n")
