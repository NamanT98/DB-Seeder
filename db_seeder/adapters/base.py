from abc import ABC, abstractmethod
from typing import Any, Dict, List, Tuple

class BaseAdapter(ABC):
    """
    Abstract Base Class defining the contract for database adapters.
    All database operations are asynchronous.
    """
    
    @abstractmethod
    async def connect(self, connection_string: str) -> None:
        """
        Establish a connection to the database.
        
        Args:
            connection_string: Connection string or path (e.g. 'sqlite:///path/to/db' or 'postgresql://...')
        """
        pass

    @abstractmethod
    async def get_tables(self) -> List[str]:
        """
        Retrieve all user-defined table names in the database.
        
        Returns:
            List of table names.
        """
        pass

    @abstractmethod
    async def get_schema(self, table_name: str) -> Dict[str, Dict[str, Any]]:
        """
        Get schema details for a table.
        
        Args:
            table_name: The name of the table to inspect.
            
        Returns:
            Dictionary mapping column name to details:
            {
                "column_name": {
                    "type": str,          # Data type (e.g. INTEGER, VARCHAR)
                    "nullable": bool,      # Whether the column is nullable
                    "primary_key": bool    # True if column is part of the primary key
                }
            }
        """
        pass

    @abstractmethod
    async def get_foreign_keys(self, table_name: str) -> List[Dict[str, str]]:
        """
        Retrieve foreign key relationships for a table.
        
        Args:
            table_name: The name of the table.
            
        Returns:
            List of dictionaries:
            [
                {
                    "column": str,            # The column in this table
                    "referred_table": str,    # The parent table being referenced
                    "referred_column": str    # The column in the parent table
                }
            ]
        """
        pass

    @abstractmethod
    async def insert_rows(self, table_name: str, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Insert rows into a table and return the inserted rows with database-generated 
        primary keys or defaults populated.
        
        Args:
            table_name: The name of the table to insert into.
            rows: List of dictionaries mapping column names to values.
            
        Returns:
            List of rows representing the inserted records with all database-generated keys.
        """
        pass

    @abstractmethod
    async def execute_query(self, query: str) -> List[Dict[str, Any]]:
        """
        Execute a SQL query (read or write) and return the results as a list of dictionaries.
        
        Args:
            query: The SQL query string.
            
        Returns:
            List of dictionaries representing rows, e.g. [{"col1": val1, "col2": val2}]
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close the database connection and release resources."""
        pass
