import pytest
from db_seeder.core.graph import topological_sort

def test_topological_sort_basic():
    # Scenario: users -> posts -> comments (where -> means references/depends on)
    # comments has FK to posts and users
    # posts has FK to users
    tables = ["comments", "posts", "users"]
    dependencies = {
        "comments": {"posts", "users"},
        "posts": {"users"},
        "users": set()
    }
    
    order = topological_sort(tables, dependencies)
    
    # Assertions: parent tables must come before child tables
    assert order.index("users") < order.index("posts")
    assert order.index("users") < order.index("comments")
    assert order.index("posts") < order.index("comments")
    assert len(order) == 3

def test_topological_sort_self_dependency():
    # Scenario: employees table has manager_id referencing employees.id
    tables = ["employees"]
    dependencies = {
        "employees": {"employees"}
    }
    
    order = topological_sort(tables, dependencies)
    assert order == ["employees"]

def test_topological_sort_cycle():
    # Scenario: table A has FK to B, B has FK to A
    tables = ["A", "B"]
    dependencies = {
        "A": {"B"},
        "B": {"A"}
    }
    
    with pytest.raises(ValueError) as excinfo:
        topological_sort(tables, dependencies)
        
    assert "Cyclical dependency detected" in str(excinfo.value)
    # Should show the cycle path A -> B -> A or B -> A -> B
    assert "A -> B -> A" in str(excinfo.value) or "B -> A -> B" in str(excinfo.value)

def test_topological_sort_multiple_roots():
    # Scenario: isolated tables and multiple independent tracks
    # A -> B
    # C (no deps)
    tables = ["A", "B", "C"]
    dependencies = {
        "A": {"B"},
        "B": set(),
        "C": set()
    }
    order = topological_sort(tables, dependencies)
    assert order.index("B") < order.index("A")
    assert "C" in order
    assert len(order) == 3
