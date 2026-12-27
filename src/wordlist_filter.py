#!/usr/bin/env python3
"""CLI para higienização, filtragem e deduplicação determinística de wordlists."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class FilterStats:
    input_lines: int = 0
    output_lines: int = 0
    dropped_empty: int = 0
    dropped_comments: int = 0
    dropped_length: int = 0
    dropped_duplicates: int = 0


def filter_entries(
    lines: list[str],
    *,
    case_fold: bool = False,
    sort_output: bool = False,
    keep_comments: bool = False,
    min_len: int | None = None,
    max_len: int | None = None,
) -> tuple[list[str], FilterStats]:
    stats = FilterStats(input_lines=len(lines))
    seen: set[str] = set()
    entries: list[str] = []

    for raw in lines:
        item = raw.strip()
        if not item:
            stats.dropped_empty += 1
            continue

        is_comment = item.startswith("#")
        if is_comment and not keep_comments:
            stats.dropped_comments += 1
            continue

        if not is_comment:
            length = len(item)
            if min_len is not None and length < min_len:
                stats.dropped_length += 1
                continue
            if max_len is not None and length > max_len:
                stats.dropped_length += 1
                continue

        key = item.casefold() if case_fold else item
        if key in seen:
            stats.dropped_duplicates += 1
            continue

        seen.add(key)
        entries.append(item)

    if sort_output:
        entries.sort(key=lambda s: (s.casefold() if case_fold else s, s))

    stats.output_lines = len(entries)
    return entries, stats


def write_atomic(dst: Path, content: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".wl_", suffix=".tmp", dir=str(dst.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_path, dst)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wordlist_filter.py",
        description="Normaliza, filtra e deduplica wordlists com escrita atómica.",
    )
    parser.add_argument("input_file", type=Path, help="Caminho da wordlist de entrada.")
    parser.add_argument("output_file", type=Path, help="Caminho da wordlist de saída.")
    parser.add_argument("--case-fold", action="store_true", help="Deduplica e ordena ignorando maiúsculas/minúsculas.")
    parser.add_argument("--sort", action="store_true", help="Ordena o resultado final.")
    parser.add_argument("--keep-comments", action="store_true", help="Mantém linhas iniciadas por '#'.")
    parser.add_argument("--min-len", type=int, default=None, help="Tamanho mínimo da entrada.")
    parser.add_argument("--max-len", type=int, default=None, help="Tamanho máximo da entrada.")
    parser.add_argument("--stats-json", type=Path, default=None, help="Exporta métricas em JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.min_len is not None and args.min_len < 0:
        print("Erro: --min-len não pode ser negativo.", file=sys.stderr)
        return 2
    if args.max_len is not None and args.max_len < 0:
        print("Erro: --max-len não pode ser negativo.", file=sys.stderr)
        return 2
    if args.min_len is not None and args.max_len is not None and args.min_len > args.max_len:
        print("Erro: --min-len não pode ser maior que --max-len.", file=sys.stderr)
        return 2

    if not args.input_file.is_file():
        print(f"Erro: ficheiro de entrada não encontrado: {args.input_file}", file=sys.stderr)
        return 1

    try:
        raw_lines = args.input_file.read_text(encoding="utf-8", errors="replace").splitlines()
        entries, stats = filter_entries(
            raw_lines,
            case_fold=args.case_fold,
            sort_output=args.sort,
            keep_comments=args.keep_comments,
            min_len=args.min_len,
            max_len=args.max_len,
        )
        payload = "\n".join(entries) + ("\n" if entries else "")
        write_atomic(args.output_file, payload)

        if args.stats_json is not None:
            stats_payload = json.dumps(asdict(stats), indent=2, ensure_ascii=False) + "\n"
            write_atomic(args.stats_json, stats_payload)
    except OSError as exc:
        print(f"Erro de E/S: {exc}", file=sys.stderr)
        return 1

    print(
        f"[+] entrada={stats.input_lines} saída={stats.output_lines} "
        f"duplicados={stats.dropped_duplicates} vazios={stats.dropped_empty} "
        f"comentários={stats.dropped_comments} tamanho={stats.dropped_length}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
