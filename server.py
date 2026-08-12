import os
from typing import Any, Dict, List
from fastmcp import FastMCP
from db_seeder.adapters.base import BaseAdapter
from db_seeder.adapters.sqlite import SQLiteAdapter
from db_seeder.adapters.postgres import PostgresAdapter
from db_seeder.core.seeder import GraphSeeder

# Create the FastMCP Server
mcp = FastMCP("Data Seeder")

# Global state for database connection
_active_adapter: BaseAdapter | None = None
_active_conn_str: str | None = None

def mask_connection_string(conn_str: str) -> str:
    """Mask credentials in database connection strings for safety."""
    if not conn_str:
        return ""
    if "@" in conn_str and (conn_str.startswith("postgres://") or conn_str.startswith("postgresql://")):
        try:
            prefix, rest = conn_str.split("://", 1)
            credentials, location = rest.split("@", 1)
            if ":" in credentials:
                user, _ = credentials.split(":", 1)
                return f"{prefix}://{user}:****@{location}"
            return f"{prefix}://{credentials}:****@{location}"
        except Exception:
            return "postgresql://****@****"
    return conn_str

async def get_adapter() -> BaseAdapter:
    """Retrieve the active adapter, or fall back to default SQLite database."""
    global _active_adapter
    if _active_adapter is None:
        # Default fallback to sqlite in the workspace
        default_db = os.environ.get("DATABASE_URL", "sqlite:///test.db")
        await _connect_database(default_db)
    
    if _active_adapter is None:
        raise RuntimeError("Failed to initialize database adapter.")
        
    return _active_adapter

async def _connect_database(connection_string: str) -> str:
    """Internal helper to connect dynamically to database without tool decorator wrapper."""
    global _active_adapter, _active_conn_str
    
    # Close existing connection if open
    if _active_adapter:
        await _active_adapter.close()
        _active_adapter = None
        _active_conn_str = None
        
    connection_string = connection_string.strip()
    
    try:
        if connection_string.startswith("postgresql://") or connection_string.startswith("postgres://"):
            adapter = PostgresAdapter()
        else:
            # Default to SQLite for other patterns
            adapter = SQLiteAdapter()
            
        await adapter.connect(connection_string)
        _active_adapter = adapter
        _active_conn_str = connection_string
        
        display_path = mask_connection_string(connection_string)
        if hasattr(adapter, "_db_path") and adapter._db_path:
            display_path = adapter._db_path
            
        return f"Successfully connected to database: {display_path}"
    except Exception as e:
        raise ValueError(f"Failed to connect to database: {e}")



@mcp.tool()
async def get_database_status() -> Dict[str, Any]:
    """
    Check the connection status and details of the active database.
    
    When to use: Use this tool at the start of a session or when you need to verify 
    which database engine (SQLite or PostgreSQL) is connected and list the available tables.
    """
    adapter = await get_adapter()
    db_type = "PostgreSQL" if isinstance(adapter, PostgresAdapter) else "SQLite"
    tables = await adapter.get_tables()
    
    return {
        "status": "connected",
        "database_type": db_type,
        "connection_string": mask_connection_string(_active_conn_str or "sqlite:///test.db"),
        "tables_count": len(tables),
        "tables": tables
    }

@mcp.tool()
async def get_schema() -> Dict[str, Any]:
    """
    Retrieve the complete schema layout of the active database.
    
    When to use: Call this tool before writing queries or generating mock data payloads. 
    It provides columns, data types, nullability, primary keys, and foreign key relationships 
    for all tables, which is necessary to plan referential insert operations.
    """
    adapter = await get_adapter()
    tables = await adapter.get_tables()
    
    schema_dump = {}
    for table in tables:
        columns = await adapter.get_schema(table)
        fks = await adapter.get_foreign_keys(table)
        schema_dump[table] = {
            "columns": columns,
            "foreign_keys": fks
        }
        
    return schema_dump

@mcp.tool()
async def insert_graph(payload: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """
    Seed mock, test, or relational data rows into the database. Supports inserting entries
    into multiple tables at the same time in a single payload.
    
    When to use: This is the PREFERRED and recommended tool for inserting data records 
    into the database. Use this instead of executing raw SQL INSERT statements. It handles 
    table dependencies, resolves auto-generated parent IDs dynamically, and ensures safe transactions.
    
    CRITICAL: The payload must map table names to a list of DICTIONARIES (not lists or arrays of values).
    Each dictionary must map column names to their values.
    
    Example input payload:
    {
      "users": [
        {
          "__temp_id": "u1",
          "name": "Alice Smith",
          "email": "alice@example.com"
        }
      ],
      "posts": [
        {
          "title": "My First Post",
          "author_id": "ref:users:u1"
        }
      ]
    }
    
    Args:
        payload: Dict mapping table name to a list of dict objects representing rows.
                 Rows can specify "__temp_id" (e.g. "u1").
                 Foreign keys can refer to parents using "ref:parent_table:temp_id" (e.g. "ref:users:u1").
    """
    adapter = await get_adapter()
    seeder = GraphSeeder(adapter)
    try:
        result = await seeder.seed(payload)
        return result
    except Exception as e:
        raise ValueError(f"Relational seeding failed: {e}")

@mcp.tool()
async def execute_query(query: str) -> Dict[str, Any]:
    """
    Execute arbitrary SQL statements on the connected database.
    
    When to use: Use this tool for read operations (e.g., SELECT queries to verify data), 
    schema modification (e.g., CREATE TABLE, ALTER TABLE, DDL statements), or updates. 
    DO NOT use this for inserting mock/seed records; use insert_graph instead.
    
    Args:
        query: SQL string to execute.
    """
    adapter = await get_adapter()
    try:
        results = await adapter.execute_query(query)
        return {
            "status": "success",
            "results_count": len(results),
            "data": results
        }
    except Exception as e:
        raise ValueError(f"Query execution failed: {e}")

if __name__ == "__main__":
    mcp.run()
