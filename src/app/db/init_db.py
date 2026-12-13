from sqlalchemy import Engine, inspect

from app.db import models
from app.db.base import Base


def init_db(engine: Engine) -> None:
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            # Hold the write lock before checking which migrations are needed.
            connection.exec_driver_sql("BEGIN IMMEDIATE")

        Base.metadata.create_all(bind=connection)
        inspector = inspect(connection)
        for model in (models.Conversation, models.Task, models.Note):
            table_name = model.__tablename__
            if not any(column["name"] == "user_id" for column in inspector.get_columns(table_name)):
                connection.exec_driver_sql(
                    f"ALTER TABLE {table_name} ADD COLUMN user_id INTEGER REFERENCES users(id)"
                )
            table = Base.metadata.tables[table_name]
            for index in table.indexes:
                if "user_id" in index.columns:
                    index.create(bind=connection, checkfirst=True)
