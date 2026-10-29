
import re
import json
import sys
from pathlib import Path

from core.rag.config import PROJECT_ROOT
POLICY_DIR = PROJECT_ROOT / "BTC-Data-Vong1-TEAMS" / "policy"
OUTPUT_FILE = PROJECT_ROOT / "core" / "rag" / "impl" / "chunks.jsonl"

# Chá»‰ nháº­n ID chunk theo Ä‘á»‹nh dáº¡ng chuáº©n [XX-nn].
CHUNK_HEADER = re.compile(
    r"^##\s+(\[[A-Za-z0-9]+(?:[-A-Za-z0-9]+)*-\d+\])(?:\s+(.*))?$"
)


def parse_markdown(file_path: Path) -> list[dict]:
    """Äá»c má»™t file Markdown vÃ  tÃ¡ch theo ID chunk chuáº©n."""
    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines()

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
    return chunks


def main():
    # Windows consoles may use a legacy code page that cannot print policy text.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not POLICY_DIR.exists():
        raise FileNotFoundError(
            f"KhÃ´ng tÃ¬m tháº¥y thÆ° má»¥c policy: {POLICY_DIR}"
        )

    files = sorted(POLICY_DIR.glob("*.md"))
    if not files:
        raise RuntimeError("KhÃ´ng tÃ¬m tháº¥y file Markdown trong policy.")

    all_chunks = []
    files_without_chunks = []

    for file_path in files:
        chunks = parse_markdown(file_path)

        if not chunks:
            files_without_chunks.append(file_path.name)

        all_chunks.extend(chunks)

    # Kiá»ƒm tra ID bá»‹ trÃ¹ng giá»¯a cÃ¡c chunk.
    ids = [chunk["chunk_id"] for chunk in all_chunks]
    duplicate_ids = sorted({
        chunk_id for chunk_id in ids
        if ids.count(chunk_id) > 1
    })

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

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



