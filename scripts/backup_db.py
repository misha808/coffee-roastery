"""Резервна копія бази SQLite.

Використовує вбудований механізм sqlite3 backup: копія узгоджена навіть тоді,
коли застосунок працює й пише в базу (на відміну від простого cp файлу).

    python scripts/backup_db.py                 # копія в <тека бази>/backups, лишаємо 7 останніх
    python scripts/backup_db.py --keep 14 --dir /app/backups
"""
import argparse
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path


def make_backup(db_path, backup_dir, keep=7, timestamp=None):
    """Створює копію бази й видаляє найстаріші, залишаючи `keep` останніх. Повертає шлях до копії."""
    if keep < 1:
        raise ValueError('keep має бути не менше 1')
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f'Базу даних не знайдено: {db_path}')

    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = (timestamp or datetime.now()).strftime('%Y%m%d-%H%M%S')
    target = backup_dir / f'{db_path.stem}-{stamp}.sqlite'

    with closing(sqlite3.connect(db_path)) as source, closing(sqlite3.connect(target)) as copy:
        source.backup(copy)

    # Імена містять дату, тож алфавітний порядок = хронологічний
    old_copies = sorted(backup_dir.glob(f'{db_path.stem}-*.sqlite'))[:-keep]
    for old in old_copies:
        old.unlink()
    return target


def main():
    default_db = os.environ.get('DATABASE_PATH') or os.environ.get('DATABASE') or 'db.sqlite'
    parser = argparse.ArgumentParser(description='Резервна копія SQLite')
    parser.add_argument('--db', default=default_db, help='шлях до бази (за замовчуванням DATABASE_PATH)')
    parser.add_argument('--dir', default=os.environ.get('BACKUP_DIR'), help='тека для копій (BACKUP_DIR)')
    parser.add_argument('--keep', type=int, default=7, help='скільки останніх копій зберігати')
    args = parser.parse_args()

    backup_dir = args.dir or os.path.join(os.path.dirname(os.path.abspath(args.db)), 'backups')
    try:
        target = make_backup(args.db, backup_dir, args.keep)
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f'Помилка: {error}', file=sys.stderr)
        return 1
    print(f'Копію створено: {target}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
