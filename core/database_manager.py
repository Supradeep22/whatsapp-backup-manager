import sqlite3
from pathlib import Path

class DatabaseManager:

    def __init__(self, database_path):
        self.database_path = Path(database_path).resolve()

        self.connection = None


    def connect(self):
        if not self.database_path.is_file():
            raise FileNotFoundError("Database file not found.")

        uri = self.database_path.as_uri() + "?mode=ro"

        self.connection = sqlite3.connect(uri, uri=True)
        self.connection.row_factory = sqlite3.Row

        print("Database connected successfully!")


    def disconnect(self):
        if self.connection:
            self.connection.close()
            self.connection = None


    def execute_query(self, query, params=()):
        if self.connection is None:
            raise RuntimeError("Database is not connected.")

        cursor = self.connection.execute(query, params)

        return [dict(row) for row in cursor.fetchall()]


    def get_tables(self):
        query = """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """

        result = self.execute_query(query)

        return [row["name"] for row in result]


    def get_table_schema(self, table_name):
        query = """
            SELECT name, type, pk
            FROM pragma_table_info(?)
        """

        return self.execute_query(query, (table_name,))


    def get_foreign_keys(self, table_name):
        query = """
            SELECT *
            FROM pragma_foreign_key_list(?)
        """

        return self.execute_query(query, (table_name,))


    def get_row_count(self, table_name):

        if table_name not in self.get_tables():
            raise ValueError("Table does not exist.")

        safe_name = table_name.replace('"', '""')

        query = f'SELECT COUNT(*) AS count FROM "{safe_name}"'

        result = self.execute_query(query)

        return result[0]['count']


    def iter_query(
        self,
        query,
        params=(),
        fetch_size=1000
    ):

        if self.connection is None:

            raise RuntimeError(
                "Database is not connected."
            )

        if fetch_size <= 0:

            raise ValueError(
                "Fetch size must be positive."
            )

        cursor = self.connection.execute(
            query,
            params
        )

        try:

            while True:

                rows = cursor.fetchmany(fetch_size)

                if not rows:
                    break

                for row in rows:

                    yield dict(row)

        finally:

            cursor.close()
    