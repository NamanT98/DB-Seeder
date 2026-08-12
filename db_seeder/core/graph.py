from typing import Dict, List, Set

def topological_sort(tables: List[str], dependencies: Dict[str, Set[str]]) -> List[str]:
    """
    Sort tables topologically based on their foreign key dependencies.
    If table A has a foreign key referencing table B, then B must be inserted before A (B -> A).
    
    Args:
        tables: List of all table names.
        dependencies: Dictionary mapping a table name to a set of tables it directly depends on
                      (i.e., tables it references via foreign keys).
                      Example: {"posts": {"users"}} means posts depends on users.
                      
    Returns:
        A list of table names in the correct topological order (parent tables first).
        
    Raises:
        ValueError: If a cyclical dependency is detected.
    """
    # 0 = UNVISITED, 1 = VISITING, 2 = VISITED
    visited: Dict[str, int] = {table: 0 for table in tables}
    order: List[str] = []
    
    def dfs(node: str, path: List[str]) -> None:
        visited[node] = 1  # VISITING
        path.append(node)
        
        # Get tables that 'node' depends on
        node_deps = dependencies.get(node, set())
        for dep in node_deps:
            # Ignore self-dependencies (e.g. self-referential foreign keys like employee.manager_id -> employee.id)
            if dep == node:
                continue
                
            if dep not in visited:
                # If dependency is not in the tables list, we can assume it's external or ignore
                continue
                
            if visited[dep] == 1:
                # Cycle detected!
                cycle_start_idx = path.index(dep)
                cycle_path = " -> ".join(path[cycle_start_idx:] + [dep])
                raise ValueError(f"Cyclical dependency detected in database schema: {cycle_path}")
            elif visited[dep] == 0:
                dfs(dep, path)
                
        visited[node] = 2  # VISITED
        path.pop()
        order.append(node)

    for table in tables:
        if visited[table] == 0:
            dfs(table, [])
            
    return order
