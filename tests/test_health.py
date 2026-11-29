"""Тести для Docker-інфраструктури: /health та скрипт резервного копіювання."""
import sqlite3
from datetime import datetime

import pytest

from scripts.backup_db import make_backup

pytestmark = pytest.mark.integration


# ------------------------------------------------------------------- /health

def test_health_is_healthy_and_public(client):
    response = client.get('/health')

    assert response.status_code == 200
    assert response.json == {'status': 'healthy', 'database': 'connected'}


def test_health_reports_unhealthy_when_database_unavailable(client, app, tmp_path):
    # Arrange: шлях до бази в теці, якої не існує
    app.config['DATABASE'] = str(tmp_path / 'no_such_dir' / 'db.sqlite')

    response = client.get('/health')

    assert response.status_code == 500
    assert response.json['status'] == 'unhealthy'


# ---------------------------------------------------------------- резервні копії

def make_db(path, rows=3):
    connection = sqlite3.connect(path)
    connection.execute('CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)')
    connection.executemany('INSERT INTO items (name) VALUES (?)', [(f'item{i}',) for i in range(rows)])
    connection.commit()
    connection.close()


def test_backup_contains_same_data(tmp_path):
    db = tmp_path / 'db.sqlite'
    make_db(db, rows=3)

    target = make_backup(db, tmp_path / 'backups')

    copy = sqlite3.connect(target)
    assert copy.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 3
    copy.close()


@pytest.mark.parametrize('keep, expected', [(1, 1), (3, 3), (10, 5)])
def test_backup_rotation_keeps_newest(tmp_path, keep, expected):
    db = tmp_path / 'db.sqlite'
    make_db(db)
    for minute in range(5):
        make_backup(db, tmp_path / 'backups', keep=keep, timestamp=datetime(2026, 1, 1, 12, minute))

    copies = sorted(p.name for p in (tmp_path / 'backups').iterdir())

    assert len(copies) == expected
    assert copies[-1] == 'db-20260101-120400.sqlite'  # найновіша лишається завжди


def test_backup_missing_database_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        make_backup(tmp_path / 'nope.sqlite', tmp_path / 'backups')
    assert not (tmp_path / 'nope.sqlite').exists()  # порожню базу не створюємо


def test_backup_keep_must_be_positive(tmp_path):
    db = tmp_path / 'db.sqlite'
    make_db(db)
    with pytest.raises(ValueError):
        make_backup(db, tmp_path / 'backups', keep=0)
