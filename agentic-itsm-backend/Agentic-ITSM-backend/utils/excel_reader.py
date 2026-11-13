import pandas as pd
from logger import enhanced_logger
from typing import List, Optional

def excel_row_to_text(row: pd.Series, headers: List[str]) -> str:
    """
    Convert a row into a readable, schema-agnostic text sentence.
    Skips empty values.
    """
    pieces = []
    for col in headers:
        value = row[col]
        if pd.notna(value):
            pieces.append(f"{col} is {value}")
    return "; ".join(pieces)


def extract_text_from_excel(
    file_bytes: bytes,
    filename: str,
    rows_per_chunk: int = 1,
    max_columns: Optional[int] = None
) -> List[str]:
    """
    Reads an Excel file and converts it into semantically meaningful, 
    Milvus-ready text chunks.

    Args:
        file_bytes (bytes): Raw Excel file bytes.
        filename (str): Name of the file (for logging).
        rows_per_chunk (int): Number of rows to combine into a single chunk.
        max_columns (Optional[int]): If set, only include first N columns per row.

    Returns:
        List[str]: List of semantic text chunks.
    """
    try:
        enhanced_logger.info(f"Reading Excel file: {filename}")
        xls = pd.ExcelFile(file_bytes)
        all_chunks = []

        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            if df.empty:
                enhanced_logger.info(f"Sheet '{sheet_name}' is empty, skipping.")
                continue

            # Ensure headers are strings
            df.columns = df.columns.map(str)

            # Optionally limit number of columns
            if max_columns:
                df = df.iloc[:, :max_columns]

            headers = df.columns.tolist()
            num_rows = len(df)

            for start_idx in range(0, num_rows, rows_per_chunk):
                end_idx = min(start_idx + rows_per_chunk, num_rows)
                chunk_rows = df.iloc[start_idx:end_idx]

                # Convert each row to text
                row_texts = [excel_row_to_text(row, headers) for _, row in chunk_rows.iterrows()]

                # Combine multiple rows into one chunk if rows_per_chunk > 1
                chunk_text = " ; ".join(row_texts)

                # Optional metadata for debugging or retrieval
                chunk_text += f" [Sheet: {sheet_name}, Rows: {start_idx + 1}-{end_idx}]"

                all_chunks.append(chunk_text)

            enhanced_logger.info(
                f"Processed sheet '{sheet_name}' with {num_rows} rows into "
                f"{(num_rows + rows_per_chunk - 1) // rows_per_chunk} chunks."
            )

        enhanced_logger.info(f"Excel file '{filename}' processed into {len(all_chunks)} chunks in total.")
        return all_chunks

    except Exception as e:
        enhanced_logger.exception(f"Failed to process Excel file: {filename}", exc_info=e)
        raise ValueError(f"Error processing Excel file: {filename}") from e