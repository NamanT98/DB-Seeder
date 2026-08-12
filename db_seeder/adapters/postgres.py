import psycopg
from psycopg.rows import dict_row
from typing import Any, Dict, List, Tuple
from db_seeder.adapters.base import BaseAdapter

class PostgresAdapter(BaseAdapter):
    """
    Asynchronous adapter for PostgreSQL databases using psycopg v3.
    """

    def __init__(self) -> None:
        self._conn: psycopg.AsyncConnection | None = None
        self._schema_name: str = "public"

    async def connect(self, connection_string: str) -> None:
        """
        Connect to PostgreSQL.
        Connection string should be a standard PostgreSQL URI: postgresql://user:pass@host:port/dbname
        """
        # Establish connection. We set autocommit=False to manage transactions manually in insert_rows.
        self._conn = await psycopg.AsyncConnection.connect(connection_string, autocommit=False)

    async def get_tables(self) -> List[str]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        query = """
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = %s AND table_type = 'BASE TABLE';
        """
        async with self._conn.cursor() as cursor:
            await cursor.execute(query, (self._schema_name,))
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    async def get_schema(self, table_name: str) -> Dict[str, Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # 1. Fetch column attributes (types, nullable)
        col_query = """
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position ASC;
        """
        
        # 2. Fetch primary key columns
        pk_query = """
            SELECT kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
              AND tc.table_schema = kcu.table_schema
            WHERE tc.constraint_type = 'PRIMARY KEY'
              AND tc.table_schema = %s
              AND tc.table_name = %s;
        """
        
        schema = {}
        async with self._conn.cursor() as cursor:
            # Get columns
            await cursor.execute(col_query, (self._schema_name, table_name))
            col_rows = await cursor.fetchall()
            
            if not col_rows:
                raise ValueError(f"Table '{table_name}' does not exist or has no columns.")
                
            # Get primary keys
            await cursor.execute(pk_query, (self._schema_name, table_name))
            pk_rows = await cursor.fetchall()
            pk_cols = {row[0] for row in pk_rows}
            
            for row in col_rows:
                col_name = row[0]
                schema[col_name] = {
                    "type": row[1].upper(),
                    "nullable": row[2] == "YES",
                    "primary_key": col_name in pk_cols
                }
                
        return schema

    async def get_foreign_keys(self, table_name: str) -> List[Dict[str, str]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # Query PostgreSQL catalog for foreign key details
        fk_query = """
            SELECT
                kcu.column_name AS column,
                ccu.table_name AS referred_table,
                ccu.column_name AS referred_column
            FROM
                information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                  ON tc.constraint_name = kcu.constraint_name
                  AND tc.table_schema = kcu.table_schema
                JOIN information_schema.constraint_column_usage AS ccu
                  ON ccu.constraint_name = tc.constraint_name
                  AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = %s
              AND tc.table_name = %s;
        """
        
        fks = []
        async with self._conn.cursor(row_factory=dict_row) as cursor:
            await cursor.execute(fk_query, (self._schema_name, table_name))
            rows = await cursor.fetchall()
            for row in rows:
                fks.append({
                    "column": row["column"],
                    "referred_table": row["referred_table"],
                    "referred_column": row["referred_column"]
                })
        return fks

    async def insert_rows(self, table_name: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        if not rows:
            return []

        inserted_rows = []
        # Use psycopg transaction block for safe atomic insertion
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cursor:
                for row in rows:
                    columns = list(row.keys())
                    values = list(row.values())
                    placeholders = ", ".join(["%s"] * len(columns))
                    
                    sql = f'INSERT INTO "{table_name}" ({", ".join(f'"{col}"' for col in columns)}) VALUES ({placeholders}) RETURNING *;'
                    try:
                        await cursor.execute(sql, values)
                        res = await cursor.fetchone()
                        inserted_rows.append(dict(res) if res else row)
                    except Exception as e:
                        raise ValueError(f"Failed to insert row in Postgres table '{table_name}': {e}")
                        
        return inserted_rows

    async def execute_query(self, query: str) -> List[Dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        # Check if it is a read query
        is_read = query.strip().upper().startswith("SELECT")
        
        async with self._conn.cursor(row_factory=dict_row) as cursor:
            await cursor.execute(query)
            if is_read:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
            else:
                await self._conn.commit()
                return [{"rows_affected": cursor.rowcount}]

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None
