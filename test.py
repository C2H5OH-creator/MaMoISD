"""Наполнение каталога и демонстрация лабораторной №5 через HTTP API."""
import sys

from src.demo_seed import SeedError, main


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SeedError as error:
        print(f"Ошибка наполнения: {error}", file=sys.stderr)
        raise SystemExit(1) from error
