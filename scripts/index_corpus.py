"""Index the Markdown policies in corpus/."""

from bisect import bisect_right
import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clients.embeddings import MAX_TOKENS, embed_passages, passage_token_counts, token_offsets
from clients.supabase.corpus_index import Chunk, sync_chunks
from entities.chunking import CHUNKING_STRATEGIES, STRUCTURE, TOKEN_WINDOW

DOCUMENT_CODE = re.compile(r"^\*\*Código de documento:\*\*\s*([\w-]+)\s*$", re.MULTILINE)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+)$", re.MULTILINE)
SECTION_NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\b")
MAX_INPUT_BYTES = 8192
WINDOW_TOKENS = 200
WINDOW_OVERLAP = 40


def read_chunks(path: Path, strategy: str = STRUCTURE) -> list[Chunk]:
    source = path.read_text(encoding="utf-8")
    code = DOCUMENT_CODE.search(source)
    if code is None:
        raise ValueError(f"{path.name}: falta el código de documento.")
    document_id = code.group(1)
    headings = list(HEADING.finditer(source))
    if not headings or headings[0].start() != 0 or headings[0].group(1) != "#":
        raise ValueError(f"{path.name}: falta el título Markdown.")

    if strategy == TOKEN_WINDOW:
        return _read_windows(source, document_id, headings)
    if strategy != STRUCTURE:
        raise ValueError("Estrategia de chunking inválida.")

    chunks = []
    heading_path: list[tuple[int, str]] = []
    ids: set[str] = set()
    for index, heading in enumerate(headings):
        level = len(heading.group(1))
        heading_path = [(depth, title) for depth, title in heading_path if depth < level]
        heading_path.append((level, heading.group(2).strip()))
        end = headings[index + 1].start() if index + 1 < len(headings) else len(source)
        body = source[heading.end():end].strip()
        if not body:
            continue
        section = SECTION_NUMBER.match(heading_path[-1][1])
        if level != 1 and section is None:
            raise ValueError(f"{path.name}: encabezado sin número de sección.")
        section_id = section.group(1) if section else None
        chunk_id = f"{document_id}::{section_id or 'header'}"
        if chunk_id in ids:
            raise ValueError(f"{path.name}: sección duplicada: {section_id}.")
        ids.add(chunk_id)
        context = "\n".join(f"{'#' * depth} {title}" for depth, title in heading_path)
        text = f"{context}\n\n{body}"
        if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
            raise ValueError(f"{path.name}: sección {section_id} demasiado larga.")
        chunks.append(Chunk(chunk_id, document_id, len(chunks), section_id, text))
    return chunks



def _read_windows(source: str, document_id: str, headings: list[re.Match[str]]) -> list[Chunk]:
    offsets = token_offsets(source)
    heading_starts = [heading.start() for heading in headings]
    chunks = []
    for start in range(0, len(offsets), WINDOW_TOKENS - WINDOW_OVERLAP):
        end = min(start + WINDOW_TOKENS, len(offsets))
        left, right = offsets[start][0], offsets[end - 1][1]
        heading = headings[bisect_right(heading_starts, left) - 1]
        section = SECTION_NUMBER.match(heading.group(2).strip())
        index = len(chunks)
        chunks.append(Chunk(
            f"{document_id}::{TOKEN_WINDOW}::{index:03d}", document_id, index,
            section.group(1) if section else None, source[left:right],
        ))
        if end == len(offsets):
            break
    return chunks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Muestra los fragmentos sin inferencia ni acceso a Supabase.")
    parser.add_argument("--check-model", action="store_true", help="Valida los fragmentos con E5 sin conectar a Supabase.")
    parser.add_argument("--strategy", choices=CHUNKING_STRATEGIES, default=STRUCTURE,
                        help="Estrategia de fragmentación (por defecto: markdown_structure).")
    args = parser.parse_args()
    try:
        paths = sorted((ROOT / "corpus").glob("*.md"))
        by_document: dict[str, list[Chunk]] = {}
        for path in paths:
            chunks = read_chunks(path, args.strategy)
            if not chunks or chunks[0].document_id in by_document:
                raise ValueError(f"{path.name}: documento vacío o código duplicado.")
            by_document[chunks[0].document_id] = chunks
            sections = ", ".join(chunk.section or "encabezado" for chunk in chunks)
            print(f"{path.name} ({chunks[0].document_id}): {len(chunks)} fragmentos. Secciones: {sections}")
        if not by_document:
            raise ValueError("No hay documentos Markdown en corpus/.")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    chunks = [chunk for document in by_document.values() for chunk in document]
    print(f"Estrategia: {args.strategy}. Total: {len(chunks)} fragmentos.")
    if args.dry_run:
        return 0

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url and not args.check_model:
        print("Configurá SUPABASE_DB_URL antes de indexar.", file=sys.stderr)
        return 1
    try:
        texts = [chunk.text for chunk in chunks]
        counts = passage_token_counts(texts)
        longest = max(counts)
        if longest > MAX_TOKENS:
            chunk = chunks[counts.index(longest)]
            print(f"{chunk.id}: {longest} tokens; E5 admite hasta {MAX_TOKENS}.", file=sys.stderr)
            return 1
        print(f"Fragmento más largo: {longest} tokens E5.")
        if args.check_model:
            vector = embed_passages([texts[counts.index(longest)]])[0]
            print(f"Modelo E5 verificado: {len(vector)} dimensiones.")
            return 0

        import psycopg

        with psycopg.connect(db_url, connect_timeout=10) as conn:
            embedded, retired = sync_chunks(conn, chunks, embed_passages, strategy=args.strategy)
    except ModuleNotFoundError:
        print("Instalá las dependencias de requirements.txt antes de indexar.", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"No se pudo indexar el corpus ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Indexación lista. Embeddings generados: {embedded}. Versiones E5 invalidadas: {retired}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
