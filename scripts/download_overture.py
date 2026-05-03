"""Download Overture Maps data for the Mons/Soignies region.

Uses DuckDB's httpfs extension to query Overture's S3 bucket directly
without downloading the entire Belgium dataset.

Bounding box for Mons/Soignies area:
- West: 3.79
- South: 50.31
- East: 4.26
- North: 50.76
"""

import duckdb
from pathlib import Path
from rich.console import Console
from rich.progress import Progress

console = Console()

# Bounding box for Mons/Soignies region
BBOX = {
    "west": 3.79,
    "south": 50.31,
    "east": 4.26,
    "north": 50.76,
}

# Overture Maps release version
OVERTURE_RELEASE = "2024-11-13.0"  # Using a stable release
S3_BASE = f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}"

OUTPUT_DIR = Path("data/overture")


def setup_duckdb() -> duckdb.DuckDBPyConnection:
    """Initialize DuckDB with spatial and httpfs extensions."""
    conn = duckdb.connect(":memory:")
    conn.execute("INSTALL httpfs;")
    conn.execute("LOAD httpfs;")
    conn.execute("INSTALL spatial;")
    conn.execute("LOAD spatial;")
    conn.execute("SET s3_region='us-west-2';")
    return conn


def download_places(conn: duckdb.DuckDBPyConnection) -> None:
    """Download Overture Places for the bbox."""
    console.print("[bold cyan]Downloading Overture Places...[/bold cyan]")
    
    query = f"""
    COPY (
        SELECT
            id as place_id,
            names.primary as name,
            categories.primary as primary_category,
            categories.alternate as alternate_categories,
            confidence,
            ST_Y(geometry) as latitude,
            ST_X(geometry) as longitude,
            addresses[1].freeform as address_freeform,
            addresses[1].locality as address_locality,
            addresses[1].postcode as address_postcode,
            addresses[1].region as address_region,
            addresses[1].country as address_country,
            sources[1].dataset as source_dataset
        FROM read_parquet('{S3_BASE}/theme=places/type=place/*')
        WHERE bbox.xmin >= {BBOX['west']}
          AND bbox.xmax <= {BBOX['east']}
          AND bbox.ymin >= {BBOX['south']}
          AND bbox.ymax <= {BBOX['north']}
    ) TO '{OUTPUT_DIR}/places.parquet' (FORMAT PARQUET);
    """
    
    conn.execute(query)
    console.print("[green]✓[/green] Places downloaded")


def download_addresses(conn: duckdb.DuckDBPyConnection) -> None:
    """Download Overture Addresses for the bbox."""
    console.print("[bold cyan]Downloading Overture Addresses...[/bold cyan]")
    
    query = f"""
    COPY (
        SELECT
            id as address_id,
            freeform,
            locality,
            postcode,
            region,
            country,
            ST_Y(geometry) as latitude,
            ST_X(geometry) as longitude
        FROM read_parquet('{S3_BASE}/theme=addresses/type=address/*')
        WHERE bbox.xmin >= {BBOX['west']}
          AND bbox.xmax <= {BBOX['east']}
          AND bbox.ymin >= {BBOX['south']}
          AND bbox.ymax <= {BBOX['north']}
    ) TO '{OUTPUT_DIR}/addresses.parquet' (FORMAT PARQUET);
    """
    
    conn.execute(query)
    console.print("[green]✓[/green] Addresses downloaded")


def download_buildings(conn: duckdb.DuckDBPyConnection) -> None:
    """Download Overture Buildings for the bbox."""
    console.print("[bold cyan]Downloading Overture Buildings...[/bold cyan]")
    
    query = f"""
    COPY (
        SELECT
            id as building_id,
            ST_AsText(geometry) as geometry_wkt,
            height,
            num_floors,
            ST_Y(ST_Centroid(geometry)) as latitude,
            ST_X(ST_Centroid(geometry)) as longitude
        FROM read_parquet('{S3_BASE}/theme=buildings/type=building/*')
        WHERE bbox.xmin >= {BBOX['west']}
          AND bbox.xmax <= {BBOX['east']}
          AND bbox.ymin >= {BBOX['south']}
          AND bbox.ymax <= {BBOX['north']}
    ) TO '{OUTPUT_DIR}/buildings.parquet' (FORMAT PARQUET);
    """
    
    conn.execute(query)
    console.print("[green]✓[/green] Buildings downloaded")


def main():
    """Download all Overture Maps datasets for the Mons region."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    console.print(f"\n[bold]Overture Maps Downloader[/bold]")
    console.print(f"Release: {OVERTURE_RELEASE}")
    console.print(f"Bbox: {BBOX}\n")
    
    conn = setup_duckdb()
    
    try:
        download_places(conn)
        download_addresses(conn)
        download_buildings(conn)
        
        console.print("\n[bold green]All datasets downloaded successfully![/bold green]")
        
        # Print file sizes
        console.print("\n[bold]Downloaded files:[/bold]")
        for f in OUTPUT_DIR.glob("*.parquet"):
            size_mb = f.stat().st_size / (1024 * 1024)
            console.print(f"  • {f.name}: {size_mb:.2f} MB")
            
    finally:
        conn.close()


if __name__ == "__main__":
    main()
