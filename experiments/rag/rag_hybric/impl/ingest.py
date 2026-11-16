
import re
import json
from time import perf_counter
from pathlib import Path

from experiments.rag.rag_hybric.config import EVALUATION_REPORT_FILE, PROJECT_ROOT

POLICY_DIR = PROJECT_ROOT / "BTC-Data-Vong1-TEAMS" / "policy"
OUTPUT_FILE = PROJECT_ROOT / "experiments" / "rag" / "rag_hybric" / "impl" / "chunks.jsonl"

CHUNK_HEADER = re.compile(
    r"^##\s+(\[[A-Za-z0-9]+(?:[-A-Za-z0-9]+)*-\d+\])(?:\s+(.*))?$"
)


def parse_markdown(file_path: Path) -> tuple[list[dict], float, float]:
    """Đọc một file Markdown và tách theo ID chunk chuẩn."""
    ingestion_started_at = perf_counter()
    content = file_path.read_text(encoding="utf-8")
    ingestion_duration_ms = (perf_counter() - ingestion_started_at) * 1000
    chunking_started_at = perf_counter()
    lines = content.splitlines()
    first_chunk_index = next(
        (index for index, line in enumerate(lines) if CHUNK_HEADER.match(line.strip())),
        len(lines),
    )
    source_note = re.sub(
        r"(?m)^\s*#+[ \t]*", "", "\n".join(lines[:first_chunk_index])
    ).strip()

    chunks = []
    current_id = None
    current_title = ""
    current_lines = []

    def save_chunk():
        if current_id is None:
            return

        text = "\n".join(current_lines).strip()
        if not text:
            return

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

            # Bộ nhãn RAG của BTC dùng ID không có ngoặc, ví dụ DT-03.
            current_id = match.group(1).strip("[]")
            current_title = match.group(2) or ""
            current_lines = []
        elif current_id is not None:
            current_lines.append(line)
    save_chunk()
    return chunks, ingestion_duration_ms, (perf_counter() - chunking_started_at) * 1000

def main():
    if not POLICY_DIR.exists():
        raise FileNotFoundError(
            f"KhÃ´ng tÃ¬m tháº¥y thÆ° má»¥c policy: {POLICY_DIR}"
        )

    files = sorted(POLICY_DIR.glob("*.md"))
    if not files:
        raise RuntimeError("Không tìm thấy file Markdown trong policy.")

    all_chunks = []
    files_without_chunks = []
    ingestion_ms = 0.0
    chunking_ms = 0.0

    for file_path in files:
        chunks, file_ingestion_ms, file_chunking_ms = parse_markdown(file_path)
        ingestion_ms += file_ingestion_ms
        chunking_ms += file_chunking_ms

        if not chunks:
            files_without_chunks.append(file_path.name)

        all_chunks.extend(chunks)

    ids = [chunk["chunk_id"] for chunk in all_chunks]
    duplicate_ids = sorted({
        chunk_id for chunk_id in ids
        if ids.count(chunk_id) > 1
    })

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    write_started_at = perf_counter()
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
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
    EVALUATION_REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    EVALUATION_REPORT_FILE.write_text(
        json.dumps({"offline_efficiency": offline_efficiency}, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"So file Markdown: {len(files)}")
    print(f"So chunk tim duoc: {len(all_chunks)}")
    print(f"So ID trung lap: {len(duplicate_ids)}")

    if duplicate_ids:
        print("ID trung lap:", duplicate_ids)

    if files_without_chunks:
        print("\nFile chua co chunk header hop le:")
        for name in files_without_chunks:
            print(f"  - {name}")

    print("\nMot so chunk dau tien:")
    for chunk in all_chunks[:5]:
        print(
            f"- {chunk['chunk_id']} | "
            f"{chunk['source_file']} | "
            f"{chunk['title']} | "
            f"{len(chunk['text'])} ky tu"
        )

    print(f"\nDa ghi ket qua vao: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
