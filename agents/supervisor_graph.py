from typing import Any, Dict, Literal, TypedDict, Optional
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode
from langchain_core.tools import tool

from agents.analyst_agent import run_query_sync
from agents.sql_builder import build_sql_from_nl


def is_sql_syntax_error(result: Dict[str, Any]) -> bool:
    """Check if the result contains a SQL syntax error."""
    # Now errors are properly flagged with ok=False
    if not result.get("ok", False):
        data = result.get("data", "")
        if isinstance(data, str):
            # Check for MySQL syntax error patterns
            error_indicators = [
                "You have an error in your SQL syntax",
                "1064 (42000)",
                "Error calling tool 'execute_read_query'",
                "MySQLInterfaceError",
                "ProgrammingError",
                "mysql.connector.errors"
            ]
            return any(indicator in data for indicator in error_indicators)
    
    return False


def extract_error_context(result: Dict[str, Any], original_sql: str) -> Dict[str, Any]:
    """Extract error context from the result for retry."""
    return {
        "original_sql": original_sql,
        "error_message": result.get("data", ""),
        "error_type": "sql_syntax_error"
    }

# Create a tool from the SQL builder function
@tool
def build_sql_tool(user_input: str) -> str:
    """Build SQL query from natural language input."""
    return build_sql_from_nl(user_input)

class SupervisorState(TypedDict, total=False):
    user_input: str
    route: Literal["analyst", "none"]
    proposed_sql: str
    result: Any
    retry_count: int
    error_context: Optional[Dict[str, Any]]

def analyst_node(state: SupervisorState) -> SupervisorState:
    # Initialize retry count if not present
    retry_count = state.get("retry_count", 0)
    
    # Use the tool to build SQL (only if not already provided)
    proposed_sql = state.get("proposed_sql")
    if not proposed_sql:
        #sql_tool = build_sql_tool
        #proposed_sql = sql_tool.invoke({"user_input": state.get("user_input", "")})
        proposed_sql = build_sql_from_nl(state.get("user_input", ""))
    
    if not proposed_sql:
        return {
            **state,
            "route": "analyst",
            "result": {"ok": False, "error": "Unable to build SQL from input."},
        }

    # Execute the SQL query
    result = run_query_sync(proposed_sql)
    
    # Check if this is a SQL syntax error and we haven't retried yet
    if is_sql_syntax_error(result) and retry_count == 0:
        print(f"DEBUG: SQL syntax error detected, attempting retry. Error: {result.get('data', '')}")
        
        # Extract error context for retry
        error_context = extract_error_context(result, proposed_sql)
        
        # Build corrected SQL with error context
        corrected_sql = build_sql_from_nl(
            state.get("user_input", ""), 
            error_context=error_context
        )
        
        if corrected_sql and corrected_sql != proposed_sql:
            print(f"DEBUG: Retrying with corrected SQL: '{corrected_sql}'")
            
            # Execute the corrected SQL
            retry_result = run_query_sync(corrected_sql)
            
            # Add the corrected SQL to the result for visibility
            if retry_result.get("ok"):
                retry_result["corrected_sql"] = corrected_sql
                retry_result["original_sql"] = proposed_sql
            else:
                # Even if retry failed, show what was attempted
                retry_result["corrected_sql"] = corrected_sql
                retry_result["original_sql"] = proposed_sql
            
            return {
                **state,
                "route": "analyst",
                "proposed_sql": corrected_sql,
                "result": retry_result,
                "retry_count": 1,
                "error_context": error_context,
            }
        else:
            print("DEBUG: No corrected SQL generated, returning original error")
            # Add information about the retry attempt even if it failed
            result["retry_attempted"] = True
            result["retry_failed_reason"] = "No corrected SQL generated"
    
    # Add SQL information to the result for visibility
    if not result.get("ok") and proposed_sql:
        result["original_sql"] = proposed_sql
        result["retry_attempted"] = retry_count > 0
    
    return {
        **state,
        "route": "analyst",
        "result": result,
        "retry_count": retry_count,
    }

def sql_builder_node(state: SupervisorState) -> SupervisorState:
    """Custom node that builds SQL from natural language."""
    # Only build SQL if not already provided
    if state.get("proposed_sql"):
        print(f"DEBUG: SQL already provided: '{state.get('proposed_sql')}'")
        return state
    
    user_input = state.get("user_input", "")
    print(f"DEBUG: Building SQL for: '{user_input}'")
    
    proposed_sql = build_sql_from_nl(user_input)
    print(f"DEBUG: Generated SQL: '{proposed_sql}'")
    
    return {
        **state,
        "proposed_sql": proposed_sql,
    }
    
def build_graph():
    graph = StateGraph(SupervisorState)
    
    # tools = [build_sql_tool]
    # tool_node = ToolNode(tools)
    graph.add_node("sql_builder", sql_builder_node)
    graph.add_node("analyst", analyst_node)
    #graph.add_node("sql_builder", tool_node)
    
    graph.set_entry_point("sql_builder")
    graph.add_edge("sql_builder", "analyst")  
    graph.add_edge("analyst", END) 
    return graph.compile()


if __name__ == "__main__":
    app = build_graph()
    # Example run
    out = app.invoke({"user_input": "Show calories top foods"})
    print(out)


