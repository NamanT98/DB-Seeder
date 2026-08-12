import re
from typing import Any, Dict, List, Set
from db_seeder.adapters.base import BaseAdapter
from db_seeder.core.graph import topological_sort

class GraphSeeder:
    """
    Core seeding engine responsible for inserting a relational graph of data.
    It resolves dependencies and replaces temporary reference strings with actual
    database-generated primary keys.
    """

    def __init__(self, adapter: BaseAdapter) -> None:
        self.adapter = adapter

    async def seed(self, payload: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
        """
        Seed the database with the provided relational graph payload.
        
        Args:
            payload: Dict mapping table name to a list of rows.
                     Rows can contain a "__temp_id" key.
                     Foreign keys can reference parent rows using "ref:parent_table:temp_id".
                     
        Returns:
            Dict containing insertion stats and mapped ID values.
        """
        if not payload:
            return {"status": "success", "message": "Empty payload provided.", "inserted": {}}

        # 1. Validate that all tables in payload exist in the database
        db_tables = await self.adapter.get_tables()
        db_tables_set = set(db_tables)
        for table in payload.keys():
            if table not in db_tables_set:
                raise ValueError(f"Table '{table}' does not exist in the database.")

        # 2. Extract database-wide schema dependencies to perform topological sort
        dependencies: Dict[str, Set[str]] = {}
        for table in db_tables:
            fks = await self.adapter.get_foreign_keys(table)
            dependencies[table] = {fk["referred_table"] for fk in fks}

        # 3. Sort tables topologically
        sorted_tables = topological_sort(db_tables, dependencies)
        
        # 4. Filter execution order to only tables present in the payload
        execution_order = [table for table in sorted_tables if table in payload]

        # 5. Insert rows table-by-table, mapping temporary IDs to actual database IDs
        # id_map: { table_name: { temp_id: real_id } }
        id_map: Dict[str, Dict[str, Any]] = {}
        insertion_counts: Dict[str, int] = {}

        # Regular expression to match "ref:table_name:temp_id"
        ref_pattern = re.compile(r"^ref:([^:]+):(.+)$")

        for table_name in execution_order:
            input_rows = payload[table_name]
            if not input_rows:
                continue

            schema = await self.adapter.get_schema(table_name)
            # Find the primary key column name (if any)
            pk_col = next((col for col, info in schema.items() if info["primary_key"]), None)

            rows_to_insert = []
            for row in input_rows:
                if not isinstance(row, dict):
                    raise ValueError(f"Record in table '{table_name}' must be a dictionary object.")
                row_copy = {}
                for col, val in row.items():
                    if col == "__temp_id":
                        continue

                    # If value is a reference string: "ref:table_name:temp_id"
                    if isinstance(val, str) and val.startswith("ref:"):
                        match = ref_pattern.match(val)
                        if match:
                            ref_table, ref_temp_id = match.groups()
                            
                            # Resolve reference from the id_map
                            if ref_table in id_map and ref_temp_id in id_map[ref_table]:
                                row_copy[col] = id_map[ref_table][ref_temp_id]
                            else:
                                raise ValueError(
                                    f"Failed to resolve reference '{val}' in table '{table_name}', column '{col}'. "
                                    f"Ensure the parent record in table '{ref_table}' exists and has a '__temp_id' matching '{ref_temp_id}'."
                                )
                        else:
                            # Not matching correct ref format, treat as normal string
                            row_copy[col] = val
                    else:
                        row_copy[col] = val
                rows_to_insert.append(row_copy)

            # Insert rows using database adapter
            inserted_rows = await self.adapter.insert_rows(table_name, rows_to_insert)

            # Map the __temp_id to the generated primary key (if table has one)
            if pk_col:
                if table_name not in id_map:
                    id_map[table_name] = {}
                
                for idx, input_row in enumerate(input_rows):
                    temp_id = input_row.get("__temp_id")
                    if temp_id is not None:
                        inserted_row = inserted_rows[idx]
                        # Capture the generated primary key
                        generated_id = inserted_row.get(pk_col)
                        if generated_id is not None:
                            id_map[table_name][str(temp_id)] = generated_id

            insertion_counts[table_name] = len(inserted_rows)

        return {
            "status": "success",
            "inserted": insertion_counts,
            "resolved_ids": id_map
        }
