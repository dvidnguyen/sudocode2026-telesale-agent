"""Chunk policy and approved team knowledge Markdown for sparse ColBERT."""

import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter

from core.btc.mock_tools import btc_dir
from core.btc.shop import approved_dir as shop_approved_dir
from core.knowledge.sparse_colbert.config import CHUNKS_FILE, EVALUATION_REPORT_FILE, PROJECT_ROOT

POLICY_DIR = btc_dir() / "policy"
APPROVED_KNOWLEDGE_DIR = shop_approved_dir(PROJECT_ROOT / "knowledge" / "approved")
OUTPUT_FILE = CHUNKS_FILE
CHUNK_HEADER = re.compile(
    r"^##\s+(\[(?:TEAMGAP-[A-Za-z0-9]{1,32}|[A-Za-z0-9]+(?:[-A-Za-z0-9]+)*-\d+)\])(?:\s+(.*))?$"
)


def parse_markdown(file_path: Path) -> tuple[list[dict[str, str]], float, float]:
    ingestion_started_at = perf_counter()
    lines = file_path.read_text(encoding="utf-8").splitlines()
    ingestion_ms = (perf_counter() - ingestion_started_at) * 1000
    chunking_started_at = perf_counter()
    first_chunk_index = next(
        (index for index, line in enumerate(lines) if CHUNK_HEADER.match(line.strip())),
        len(lines),
    )
    source_note = re.sub(
        r"(?m)^\s*#+[ \t]*", "", "\n".join(lines[:first_chunk_index])
    ).strip()
    chunks: list[dict[str, str]] = []
    current_id: str | None = None
    current_title = ""
    current_lines: list[str] = []

    def save_chunk() -> None:
        if current_id is None:
            return
        text = "\n".join(current_lines).strip()
        if text:
            chunks.append({
                "chunk_id": current_id,
                "source_file": file_path.name,
                "source_note": source_note,
                "title": current_title,
                "text": text,
            })

    for line in lines:
        match = CHUNK_HEADER.match(line.strip())
        if match:
            save_chunk()
            current_id = match.group(1).strip("[]")
            current_title = match.group(2) or ""
            current_lines = []
        elif current_id is not None:
            current_lines.append(line)
    save_chunk()
    return chunks, ingestion_ms, (perf_counter() - chunking_started_at) * 1000


def ingest_chunks(
    *,
    policy_dir: Path | None = None,
    approved_dir: Path | None = None,
    output_file: Path | None = None,
    report_file: Path | None = None,
    write_report: bool = True,
) -> dict:
    """Ingest BTC policy docs plus approved C.5 knowledge docs into `chunks.jsonl`."""
    policy_root = policy_dir or POLICY_DIR
    approved_root = approved_dir or APPROVED_KNOWLEDGE_DIR
    target_output = output_file or OUTPUT_FILE
    target_report = report_file or EVALUATION_REPORT_FILE
    if not policy_root.exists():
        raise FileNotFoundError(f"Không tìm thấy thư mục policy: {policy_root}")
    files = sorted(policy_root.glob("*.md"))
    if not files:
        raise RuntimeError("Không tìm thấy file Markdown trong policy.")
    files += sorted(approved_root.rglob("*.md"))

    chunks: list[dict[str, str]] = []
    ingestion_ms = 0.0
    chunking_ms = 0.0
    files_without_chunks: list[str] = []
    for file_path in files:
        file_chunks, file_ingestion_ms, file_chunking_ms = parse_markdown(file_path)
        chunks.extend(file_chunks)
        ingestion_ms += file_ingestion_ms
        chunking_ms += file_chunking_ms
        if not file_chunks:
            files_without_chunks.append(file_path.name)

    counts = Counter(chunk["chunk_id"] for chunk in chunks)
    duplicates = sorted(chunk_id for chunk_id, count in counts.items() if count > 1)
    if duplicates:
        raise ValueError(f"Duplicate chunk IDs: {duplicates}")
    target_output.parent.mkdir(parents=True, exist_ok=True)
    write_started_at = perf_counter()
    with target_output.open("w", encoding="utf-8") as output:
        for chunk in chunks:
            output.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    ingestion_ms += (perf_counter() - write_started_at) * 1000

    offline_efficiency = {
        "ingestion_ms": round(ingestion_ms, 3),
        "chunking_ms": round(chunking_ms, 3),
        "embedding_ms": None,
        "indexing_ms": None,
        "total_ms": None,
        "unit": "ms",
        "complete": False,
    }
    if write_report:
        target_report.parent.mkdir(parents=True, exist_ok=True)
        target_report.write_text(
            json.dumps({"offline_efficiency": offline_efficiency}, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        "files": len(files),
        "chunks": len(chunks),
        "duplicates": len(duplicates),
        "files_without_chunks": files_without_chunks,
        "output_file": str(target_output),
    }


def main() -> None:
    stats = ingest_chunks(write_report=True)
    print(f"Files: {stats['files']} | Chunks: {stats['chunks']} | Duplicate IDs: {stats['duplicates']}")
    if stats["files_without_chunks"]:
        print(f"Files without valid chunk headers: {stats['files_without_chunks']}")
    print(f"Chunks saved to: {stats['output_file']}")


if __name__ == "__main__":
    main()
