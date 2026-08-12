import os
import sqlite3
import pytest
import pytest_asyncio
from db_seeder.adapters.sqlite import SQLiteAdapter
from db_seeder.core.seeder import GraphSeeder

@pytest_asyncio.fixture
async def sqlite_adapter(tmp_path):
    """Fixture to set up a clean SQLite database with a relational schema."""
    db_file = tmp_path / "test.db"
    conn_str = f"sqlite:///{db_file}"
    
    # Create the tables synchronously first to simplify setup
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    
    # Enable foreign keys
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    # Create tables
    cursor.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL
        );
    """)
    cursor.execute("""
        CREATE TABLE posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author_id INTEGER NOT NULL,
            FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)
    conn.commit()
    conn.close()
    
    # Initialize and connect the async adapter
    adapter = SQLiteAdapter()
    await adapter.connect(conn_str)
    
    # Ensure foreign keys are active on the async connection session too
    await adapter._conn.execute("PRAGMA foreign_keys = ON;")
    
    yield adapter
    
    await adapter.close()

@pytest.mark.asyncio
async def test_sqlite_seeder_success(sqlite_adapter):
    seeder = GraphSeeder(sqlite_adapter)
    
    # payload with related data and temporary IDs
    payload = {
        "posts": [
            {
                "title": "Alice's First Post",
                "author_id": "ref:users:alice_temp"
            },
            {
                "title": "Bob's First Post",
                "author_id": "ref:users:bob_temp"
            },
            {
                "title": "Alice's Second Post",
                "author_id": "ref:users:alice_temp"
            }
        ],
        "users": [
            {
                "__temp_id": "alice_temp",
                "name": "Alice Smith",
                "email": "alice@example.com"
            },
            {
                "__temp_id": "bob_temp",
                "name": "Bob Jones",
                "email": "bob@example.com"
            }
        ]
    }
    
    result = await seeder.seed(payload)
    
    # Check results structure
    assert result["status"] == "success"
    assert result["inserted"]["users"] == 2
    assert result["inserted"]["posts"] == 3
    
    # Check that IDs were resolved and stored
    resolved_users = result["resolved_ids"]["users"]
    assert "alice_temp" in resolved_users
    assert "bob_temp" in resolved_users
    
    alice_id = resolved_users["alice_temp"]
    bob_id = resolved_users["bob_temp"]
    
    # Verify that database actually contains the records with correctly matched keys
    db_posts = await sqlite_adapter.execute_query("SELECT title, author_id FROM posts ORDER BY id ASC;")
    assert len(db_posts) == 3
    
    # Alice's First Post
    assert db_posts[0]["title"] == "Alice's First Post"
    assert db_posts[0]["author_id"] == alice_id
    
    # Bob's First Post
    assert db_posts[1]["title"] == "Bob's First Post"
    assert db_posts[1]["author_id"] == bob_id
    
    # Alice's Second Post
    assert db_posts[2]["title"] == "Alice's Second Post"
    assert db_posts[2]["author_id"] == alice_id

@pytest.mark.asyncio
async def test_sqlite_seeder_invalid_reference(sqlite_adapter):
    seeder = GraphSeeder(sqlite_adapter)
    
    payload = {
        "posts": [
            {
                "title": "Orphaned Post",
                "author_id": "ref:users:nonexistent_temp"
            }
        ],
        "users": [
            {
                "__temp_id": "alice_temp",
                "name": "Alice",
                "email": "alice@example.com"
            }
        ]
    }
    
    # Seeding should fail because the ref cannot be resolved
    with pytest.raises(ValueError) as excinfo:
        await seeder.seed(payload)
        
    assert "Failed to resolve reference" in str(excinfo.value)
    assert "nonexistent_temp" in str(excinfo.value)

@pytest.mark.asyncio
async def test_sqlite_seeder_invalid_record_type(sqlite_adapter):
    seeder = GraphSeeder(sqlite_adapter)
    payload = {
        "users": [
            [1, "John Doe", "john@example.com"]  # List instead of dict
        ]
    }
    with pytest.raises(ValueError) as excinfo:
        await seeder.seed(payload)
    assert "must be a dictionary object" in str(excinfo.value)


