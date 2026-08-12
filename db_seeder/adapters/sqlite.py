import os
import aiosqlite
from typing import Any, Dict, List, Tuple
from db_seeder.adapters.base import BaseAdapter

class SQLiteAdapter(BaseAdapter):
    """
    Asynchronous adapter for SQLite databases using aiosqlite.
    """

    def __init__(self) -> None:
        self._conn: aiosqlite.Connection | None = None
        self._db_path: str | None = None

    async def connect(self, connection_string: str) -> None:
        """
        Connect to SQLite database.
        Supports connection strings like 'sqlite:///path/to/db.sqlite' or just '/path/to/db.sqlite'.
        """
        import os
        path = connection_string
        if path.startswith("sqlite:///"):
            path = path[len("sqlite:///"):]
        
        # If the path is relative and not in-memory, resolve it relative to the project root
        if path != ":memory:" and not os.path.isabs(path):
            # This file is located in db_seeder/adapters/sqlite.py (3 levels deep from root)
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            path = os.path.abspath(os.path.join(base_dir, path))
            
        self._db_path = path
        self._conn = await aiosqlite.connect(self._db_path)
        self._conn.row_factory = aiosqlite.Row

    async def get_tables(self) -> List[str]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        query = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
        async with self._conn.execute(query) as cursor:
            rows = await cursor.fetchall()
            return [row["name"] for row in rows]

    async def get_schema(self, table_name: str) -> Dict[str, Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # PRAGMA table_info returns: cid, name, type, notnull, dflt_value, pk
        query = f"PRAGMA table_info({table_name});"
        schema = {}
        try:
            async with self._conn.execute(query) as cursor:
                rows = await cursor.fetchall()
                for row in rows:
                    schema[row["name"]] = {
                        "type": row["type"].upper(),
                        "nullable": not bool(row["notnull"]),
                        "primary_key": bool(row["pk"])
                    }
        except Exception as e:
            raise ValueError(f"Error reading schema for table '{table_name}': {e}")
        
        return schema

    async def get_foreign_keys(self, table_name: str) -> List[Dict[str, str]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # PRAGMA foreign_key_list returns: id, seq, table, from, to, on_update, on_delete, match
        query = f"PRAGMA foreign_key_list({table_name});"
        fks = []
        try:
            async with self._conn.execute(query) as cursor:
                rows = await cursor.fetchall()
                for row in rows:
                    # SQLite foreign key could have 'to' as None if it targets the primary key of the parent table implicitly
                    to_col = row["to"]
                    if not to_col:
                        # Fallback: if 'to' is not specified, it references the primary key of the referred table
                        parent_schema = await self.get_schema(row["table"])
                        pk_cols = [col for col, info in parent_schema.items() if info["primary_key"]]
                        to_col = pk_cols[0] if pk_cols else "id"

                    fks.append({
                        "column": row["from"],
                        "referred_table": row["table"],
                        "referred_column": to_col
                    })
        except Exception as e:
            raise ValueError(f"Error reading foreign keys for table '{table_name}': {e}")
        
        return fks

    async def insert_rows(self, table_name: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        if not rows:
            return []

        schema = await self.get_schema(table_name)
        pk_column = next((col for col, info in schema.items() if info["primary_key"]), None)

        inserted_rows = []
        # Insert one by one to capture generated keys (cursor.lastrowid) reliably per row
        async with self._conn.execute("BEGIN TRANSACTION;") as _:
            try:
                for row in rows:
                    columns = list(row.keys())
                    values = list(row.values())
                    placeholders = ", ".join(["?"] * len(columns))
                    
                    sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
                    
                    async with self._conn.execute(sql, values) as cursor:
                        # Copy the row dict so we don't mutate input parameters
                        new_row = dict(row)
                        if pk_column and pk_column not in row:
                            if cursor.lastrowid is not None:
                                new_row[pk_column] = cursor.lastrowid
                        inserted_rows.append(new_row)
                await self._conn.commit()
            except Exception as e:
                await self._conn.rollback()
                raise ValueError(f"Failed to insert rows into '{table_name}': {e}")
                
        return inserted_rows

    async def execute_query(self, query: str) -> List[Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # Check if it is a read query
        is_read = query.strip().upper().startswith("SELECT") or query.strip().upper().startswith("PRAGMA")
        
        async with self._conn.execute(query) as cursor:
            if is_read:
                # fetchall returns Row objects because row_factory is Row.
                # Convert SQLite Row objects to standard python dicts
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
            else:
                await self._conn.commit()
                return [{"rows_affected": cursor.rowcount}]

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None
