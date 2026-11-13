"""
Check what's in the parquet files
"""

import pandas as pd
from pathlib import Path

output_path = Path("output")

print("\n" + "="*70)
print("Checking Parquet Files")
print("="*70 + "\n")

# Check entities
entities_file = output_path / "entities.parquet"
if entities_file.exists():
    df = pd.read_parquet(entities_file)
    print(f"→ entities.parquet:")
    print(f"  Rows: {len(df)}")
    print(f"  Columns: {list(df.columns)}")
    print(f"\n  Sample row:")
    print(df.iloc[0].to_dict())
    print()

# Check relationships
rel_file = output_path / "relationships.parquet"
if rel_file.exists():
    df = pd.read_parquet(rel_file)
    print(f"→ relationships.parquet:")
    print(f"  Rows: {len(df)}")
    print(f"  Columns: {list(df.columns)}")
    print(f"\n  Sample row:")
    print(df.iloc[0].to_dict())
    print()

# Check text units
text_file = output_path / "text_units.parquet"
if text_file.exists():
    df = pd.read_parquet(text_file)
    print(f"→ text_units.parquet:")
    print(f"  Rows: {len(df)}")
    print(f"  Columns: {list(df.columns)}")
    print()

# Check communities
comm_file = output_path / "community_reports.parquet"
if comm_file.exists():
    df = pd.read_parquet(comm_file)
    print(f"→ community_reports.parquet:")
    print(f"  Rows: {len(df)}")
    print(f"  Columns: {list(df.columns)}")
    print()


docs_file = output_path / "documents.parquet"
if docs_file.exists():
    df = pd.read_parquet(docs_file)
    print(f"→ documents.parquet:")
    print(f"  Rows: {len(df)}")
    print(f"  Columns: {list(df.columns)}") 
    print(f"Title col is - {df['title'][0]}")
    # print(f"\n  Sample row:")
    # print(df.iloc[0].to_dict())
    print()