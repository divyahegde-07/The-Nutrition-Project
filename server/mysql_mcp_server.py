from dotenv import load_dotenv
import os
import sys
from pathlib import Path
import mysql.connector
from fastmcp import FastMCP
from langsmith import traceable, trace 
from fastmcp import tool

# Ensure FastMCP doesn't print banners or logs to stdout (breaks MCP stdio)
os.environ.setdefault("FASTMCP_NO_BANNER", "1")
os.environ.setdefault("FASTMCP_SUPPRESS_BANNER", "1")

# Load environment variables from .env file (relative to project root)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / '.env')

# Connect to MySQL
try:
    
    mysql_conn = mysql.connector.connect(
        host=os.getenv("MYSQL_URL"),
        port=os.getenv("MYSQL_PORT","3306"),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        database=os.getenv("MYSQL_DB")
    )
    print("Successfully connected to MySQL database.", file=sys.stderr)
except mysql.connector.Error as err:
    print(f"Error connecting to MySQL: {err}", file=sys.stderr)
    exit(1)

# Create FastMCP server
mcp = FastMCP(name="MySQL MCP Server")

@traceable(run_type="tool")
@mcp.tool()
def get_all_tables() -> list:
    """Retrieves a list of all tables in the connected MySQL database."""
    cursor = mysql_conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [table[0] for table in cursor.fetchall()]
    cursor.close()
    return tables

@traceable(run_type="tool")
@mcp.tool()
def execute_read_query(query: str) -> list:
    """Executes a read-only SQL query and returns the results."""
    if not query.lower().startswith("select"):
        raise ValueError("Only SELECT queries are allowed for this tool.")
    
    cursor = mysql_conn.cursor(dictionary=True) # Return results as dictionaries
    cursor.execute(query)
    results = cursor.fetchall()
    cursor.close()
    return results

@traceable(run_type="tool")
@mcp.tool()
def get_schema() -> dict:
    """Get the schema of all tables (columns and types)."""
    cursor = mysql_conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [table[0] for table in cursor.fetchall()]

    schema = {}
    for table in tables:
        cursor.execute(f"DESCRIBE {table}")
        schema[table] = [{"Field": row[0], "Type": row[1]} for row in cursor.fetchall()]
    
    cursor.close()
    return schema

# Add more tools/resources as needed for specific database interactions (e.g., fetching schema, specific data)

if __name__ == "__main__":
    mcp.run()