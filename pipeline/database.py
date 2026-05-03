"""ClickHouse database interface.

Handles connections, data loading, and querying.
"""

import clickhouse_connect
from clickhouse_connect.driver.client import Client
import polars as pl
from typing import List, Dict, Any, Optional
from pathlib import Path
from rich.console import Console

console = Console()


class ClickHouseDB:
    """ClickHouse database interface."""
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8123,
        user: str = "admin",
        password: str = "admin",
        database: str = "infobelpro",
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.client: Optional[Client] = None
    
    def connect(self) -> Client:
        """Establish connection to ClickHouse."""
        if self.client is None:
            self.client = clickhouse_connect.get_client(
                host=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                database=self.database,
            )
        return self.client
    
    def close(self):
        """Close the connection."""
        if self.client:
            self.client.close()
            self.client = None
    
    def execute(self, query: str) -> Any:
        """Execute a query."""
        client = self.connect()
        return client.command(query)
    
    def query_df(self, query: str) -> pl.DataFrame:
        """Execute a query and return result as Polars DataFrame."""
        client = self.connect()
        result = client.query(query)
        return pl.from_arrow(result.result_arrow)
    
    def insert_dataframe(
        self,
        table_name: str,
        df: pl.DataFrame,
        batch_size: int = 10000,
    ):
        """Insert a Polars DataFrame into ClickHouse."""
        client = self.connect()
        
        # Convert to Arrow for efficient insertion
        arrow_table = df.to_arrow()
        
        console.print(f"[cyan]Inserting {len(df):,} rows into {table_name}...[/cyan]")
        
        # Insert in batches
        total_rows = len(df)
        for i in range(0, total_rows, batch_size):
            end = min(i + batch_size, total_rows)
            batch = arrow_table.slice(i, end - i)
            client.insert_arrow(table_name, batch)
            
            if (i + batch_size) % 50000 == 0:
                console.print(f"  Progress: {end:,}/{total_rows:,} rows")
        
        console.print(f"[green]✓[/green] Inserted {total_rows:,} rows into {table_name}")
    
    def load_companies(self, parquet_path: Path):
        """Load companies from parquet file."""
        console.print(f"[bold cyan]Loading companies from {parquet_path}...[/bold cyan]")
        
        df = pl.read_parquet(parquet_path)
        
        # Add parsed address columns (will be populated later)
        df = df.with_columns([
            pl.lit(None, dtype=pl.Utf8).alias("parsed_street"),
            pl.lit(None, dtype=pl.Utf8).alias("parsed_number"),
            pl.lit(None, dtype=pl.Utf8).alias("parsed_postcode"),
            pl.lit(None, dtype=pl.Utf8).alias("parsed_city"),
            pl.lit(None, dtype=pl.Utf8).alias("parsed_country"),
        ])
        
        self.insert_dataframe("companies", df)
    
    def load_overture_places(self, parquet_path: Path):
        """Load Overture places from parquet file."""
        console.print(f"[bold cyan]Loading Overture places from {parquet_path}...[/bold cyan]")
        
        df = pl.read_parquet(parquet_path)
        
        # Map columns to expected schema
        df = df.select([
            pl.col("place_id"),
            pl.col("name"),
            pl.col("primary_category").fill_null("").alias("primary_category_temp"),
            pl.col("confidence"),
            pl.col("latitude"),
            pl.col("longitude"),
            pl.col("address_freeform"),
            pl.col("address_locality"),
            pl.col("address_postcode"),
            pl.col("address_region"),
            pl.col("address_country"),
        ])
        
        # Create categories array from primary category
        df = df.with_columns([
            pl.when(pl.col("primary_category_temp") != "")
            .then(pl.col("primary_category_temp").str.split(","))
            .otherwise(pl.lit([]))
            .alias("categories")
        ]).drop("primary_category_temp")
        
        # Add placeholder for gers_id
        df = df.with_columns([
            pl.lit(None, dtype=pl.Utf8).alias("gers_id")
        ])
        
        self.insert_dataframe("overture_places", df)
    
    def load_overture_addresses(self, parquet_path: Path):
        """Load Overture addresses from parquet file."""
        console.print(f"[bold cyan]Loading Overture addresses from {parquet_path}...[/bold cyan]")
        
        df = pl.read_parquet(parquet_path)
        self.insert_dataframe("overture_addresses", df)
    
    def load_overture_buildings(self, parquet_path: Path):
        """Load Overture buildings from parquet file."""
        console.print(f"[bold cyan]Loading Overture buildings from {parquet_path}...[/bold cyan]")
        
        df = pl.read_parquet(parquet_path)
        
        # Ensure required columns exist
        df = df.select([
            pl.col("building_id"),
            pl.col("geometry_wkt"),
            pl.col("latitude"),
            pl.col("longitude"),
        ])
        
        # Add optional columns if they don't exist
        if "num_floors" not in df.columns:
            df = df.with_columns([pl.lit(None, dtype=pl.Int32).alias("num_floors")])
        if "height" not in df.columns:
            df = df.with_columns([pl.lit(None, dtype=pl.Float32).alias("height")])
        
        self.insert_dataframe("overture_buildings", df)
    
    def get_match_statistics(self) -> pl.DataFrame:
        """Get match statistics from enriched companies."""
        query = """
        SELECT
            match_type,
            count() as count,
            round(count() * 100.0 / (SELECT count() FROM enriched_companies), 2) as percentage,
            round(avg(match_confidence), 4) as avg_confidence,
            round(min(match_confidence), 4) as min_confidence,
            round(max(match_confidence), 4) as max_confidence
        FROM enriched_companies
        GROUP BY match_type
        ORDER BY count DESC
        """
        return self.query_df(query)
    
    def get_match_methods(self) -> pl.DataFrame:
        """Get distribution of match methods."""
        query = """
        SELECT
            match_method,
            match_type,
            count() as count
        FROM enriched_companies
        WHERE match_type != 'NO_MATCH'
        GROUP BY match_method, match_type
        ORDER BY count DESC
        """
        return self.query_df(query)
