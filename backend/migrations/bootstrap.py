"""Initial schema for a fresh Compose volume."""
from sqlalchemy import inspect, text

from src.models.account import Account
from src.models.audit import Event
from src.models.dataset import Dataset
from src.models.review import Review
from src.models.run import Run

SCHEMA = (Account, Dataset, Run, Review, Event)
COLUMNS = {
    "conclusion_key": "VARCHAR(80)",
}


def migrate(engine):
    tables = [model.__table__ for model in SCHEMA]
    Account.metadata.create_all(engine, tables=tables)
    # 已有数据卷不会重建表，这里补上后加的列与唯一约束（幂等）。
    present = {column["name"] for column in inspect(engine).get_columns(Run.__tablename__)}
    with engine.begin() as connection:
        for name, definition in COLUMNS.items():
            if name not in present:
                connection.execute(text(f"ALTER TABLE {Run.__tablename__} ADD COLUMN {name} {definition}"))
        connection.execute(text(
            f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{Run.__tablename__}_conclusion_key "
            f"ON {Run.__tablename__} (conclusion_key)"
        ))
