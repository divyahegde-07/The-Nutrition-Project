# Supervisor Agent Graph Architecture

## Graph Structure

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           SUPERVISOR AGENT GRAPH                               │
└─────────────────────────────────────────────────────────────────────────────────┘

                    ┌─────────────────┐
                    │   START/INPUT   │
                    │  user_input     │
                    └─────────┬───────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │  SQL_BUILDER    │
                    │     NODE        │
                    │                 │
                    │ • build_sql_from_nl() │
                    │ • OpenAI API call     │
                    │ • Schema context      │
                    │ • Error context       │
                    └─────────┬───────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │   ANALYST       │
                    │     NODE        │
                    │                 │
                    │ • run_query_sync() │
                    │ • Error detection   │
                    │ • Retry mechanism   │
                    │ • Fallback logic    │
                    └─────────┬───────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │      END        │
                    │   Final Result  │
                    └─────────────────┘
```

## Detailed Node Breakdown

### 1. SQL_BUILDER NODE
```
┌─────────────────────────────────────────────────────────────────┐
│                        SQL_BUILDER NODE                        │
├─────────────────────────────────────────────────────────────────┤
│ Input: SupervisorState                                         │
│ Output: SupervisorState with proposed_sql                     │
│                                                                 │
│ Logic:                                                         │
│ ┌─────────────────────────────────────────────────────────────┐ │
│ │ if state.get("proposed_sql"):                              │ │
│ │   └─ Return state unchanged (SQL already provided)         │ │
│ │ else:                                                      │ │
│ │   └─ Call build_sql_from_nl(user_input)                   │ │
│ └─────────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Tool Calls:                                                    │
│ • build_sql_from_nl() - OpenAI API call                       │
│ • get_schema_sync() - Database schema retrieval               │
│                                                                 │
│ Error Handling:                                                │
│ • Returns empty string if OpenAI API fails                    │
│ • Continues to analyst node regardless                        │
└─────────────────────────────────────────────────────────────────┘
```

### 2. ANALYST NODE
```
┌─────────────────────────────────────────────────────────────────┐
│                         ANALYST NODE                           │
├─────────────────────────────────────────────────────────────────┤
│ Input: SupervisorState                                         │
│ Output: SupervisorState with result                            │
│                                                                 │
│ Logic Flow:                                                    │
│ ┌─────────────────────────────────────────────────────────────┐ │
│ │ 1. Get proposed_sql from state                             │ │
│ │ 2. Execute SQL: run_query_sync(proposed_sql)               │ │
│ │ 3. Check for syntax errors: is_sql_syntax_error(result)    │ │
│ │ 4. If error AND retry_count == 0:                          │ │
│ │    └─ RETRY MECHANISM                                       │ │
│ │ 5. Return final result                                      │ │
│ └─────────────────────────────────────────────────────────────┘ │
│                                                                 │
│ Tool Calls:                                                    │
│ • run_query_sync() - Execute SQL via MCP                      │
│ • build_sql_from_nl() - Generate corrected SQL (retry)        │
│                                                                 │
│ Error Detection:                                               │
│ • MySQL syntax errors (1064, 1054, 1146, etc.)               │
│ • "You have an error in your SQL syntax"                      │
│ • "Error calling tool 'execute_read_query'"                   │
│ • "MySQLInterfaceError", "ProgrammingError"                   │
└─────────────────────────────────────────────────────────────────┘
```

## Retry Mechanism (One-Try Fallback)

```
┌─────────────────────────────────────────────────────────────────┐
│                    RETRY MECHANISM FLOW                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────────┐    ┌─────────────────┐                   │
│  │ SQL Execution   │───▶│ Error Detected? │                   │
│  │ (First Attempt) │    │                 │                   │
│  └─────────────────┘    └─────────┬───────┘                   │
│                                   │                           │
│                                   ▼                           │
│                          ┌─────────────────┐                   │
│                          │ retry_count==0? │                   │
│                          │                 │                   │
│                          └─────────┬───────┘                   │
│                                    │                           │
│                                    ▼                           │
│                           ┌─────────────────┐                  │
│                           │ Extract Error   │                  │
│                           │ Context         │                  │
│                           └─────────┬───────┘                  │
│                                     │                          │
│                                     ▼                          │
│                            ┌─────────────────┐                 │
│                            │ Generate        │                 │
│                            │ Corrected SQL   │                 │
│                            │ (with context)  │                 │
│                            └─────────┬───────┘                 │
│                                      │                         │
│                                      ▼                         │
│                             ┌─────────────────┐                │
│                             │ Execute         │                │
│                             │ Corrected SQL   │                │
│                             └─────────┬───────┘                │
│                                       │                        │
│                                       ▼                        │
│                              ┌─────────────────┐               │
│                              │ Return Result   │               │
│                              │ (with SQL info) │               │
│                              └─────────────────┘               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## State Management

```
┌─────────────────────────────────────────────────────────────────┐
│                      SUPERVISOR STATE                          │
├─────────────────────────────────────────────────────────────────┤
│ SupervisorState {                                               │
│   user_input: str                    # Original user query     │
│   route: Literal["analyst", "none"]  # Current route           │
│   proposed_sql: str                  # Generated SQL           │
│   result: Any                        # Query result            │
│   retry_count: int                   # Retry attempts (0 or 1) │
│   error_context: Optional[Dict]      # Error details for retry │
│ }                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Error Context Structure

```
┌─────────────────────────────────────────────────────────────────┐
│                      ERROR CONTEXT                             │
├─────────────────────────────────────────────────────────────────┤
│ error_context {                                                 │
│   original_sql: str              # The problematic SQL         │
│   error_message: str             # Full MySQL error stack      │
│   error_type: "sql_syntax_error" # Error classification        │
│ }                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Result Structure (Enhanced)

```
┌─────────────────────────────────────────────────────────────────┐
│                      RESULT STRUCTURE                          │
├─────────────────────────────────────────────────────────────────┤
│ result {                                                         │
│   ok: bool                       # Success/failure status      │
│   data: str                      # Query results or error msg  │
│   error: str                     # Error classification         │
│   original_sql: str              # Original SQL (if error)     │
│   corrected_sql: str             # AI-corrected SQL (if retry) │
│   retry_attempted: bool          # Whether retry was tried     │
│   retry_failed_reason: str       # Why retry failed (if any)   │
│ }                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Tool Integration

```
┌─────────────────────────────────────────────────────────────────┐
│                        TOOL INTEGRATION                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────────┐    ┌─────────────────┐                   │
│  │ OpenAI API      │    │ MySQL MCP       │                   │
│  │                 │    │ Server          │                   │
│  │ • SQL Generation│    │                 │                   │
│  │ • Error Context │    │ • execute_read_query()             │
│  │ • Schema Aware  │    │ • get_schema()                     │
│  │ • Nutrition     │    │ • get_all_tables()                 │
│  │   Specific      │    │                 │                   │
│  └─────────────────┘    └─────────────────┘                   │
│           │                       │                           │
│           ▼                       ▼                           │
│  ┌─────────────────┐    ┌─────────────────┐                   │
│  │ build_sql_from_nl│    │ run_query_sync  │                   │
│  │                 │    │                 │                   │
│  │ • Natural Lang  │    │ • SQL Execution │                   │
│  │   to SQL        │    │ • Error Capture │                   │
│  │ • Error Context │    │ • Result Format │                   │
│  │ • Retry Logic   │    │ • Fallback Msg  │                   │
│  └─────────────────┘    └─────────────────┘                   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Fallback Mechanisms

```
┌─────────────────────────────────────────────────────────────────┐
│                      FALLBACK MECHANISMS                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ 1. SQL Generation Failure:                                     │
│    └─ Returns: {"ok": false, "error": "Unable to build SQL"}   │
│                                                                 │
│ 2. SQL Syntax Error (No Retry):                                │
│    └─ Returns: {"ok": false, "data": "full error stack"}       │
│                                                                 │
│ 3. SQL Syntax Error (Retry Failed):                            │
│    └─ Returns: {"ok": false, "data": "original error",         │
│                 "retry_attempted": true,                        │
│                 "retry_failed_reason": "No corrected SQL"}      │
│                                                                 │
│ 4. No Query Results:                                            │
│    └─ Returns: {"ok": true, "data": "No rows present in data"} │
│                                                                 │
│ 5. Database Connection Error:                                   │
│    └─ Returns: {"ok": false, "error": "connection error"}      │
│                                                                 │
│ 6. Retry Limit Exceeded:                                        │
│    └─ Returns: Original error (no infinite retry)              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Complete Flow Example

```
┌─────────────────────────────────────────────────────────────────┐
│                    COMPLETE FLOW EXAMPLE                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ 1. User Input: "Find high calorie foods"                       │
│                                                                 │
│ 2. SQL_BUILDER:                                                 │
│    └─ Generates: "SELECT * FROM nutrients WHERE calories > 100"│
│                                                                 │
│ 3. ANALYST (First Attempt):                                     │
│    └─ Executes SQL → Success → Returns results                 │
│                                                                 │
│ OR (Error Scenario):                                            │
│                                                                 │
│ 3. ANALYST (First Attempt):                                     │
│    └─ Executes SQL → Syntax Error → Detects error              │
│                                                                 │
│ 4. RETRY MECHANISM:                                             │
│    └─ Extracts error context                                    │
│    └─ Calls build_sql_from_nl with error context               │
│    └─ Generates: "SELECT name, calories FROM nutrients         │
│                   WHERE calories > 100 ORDER BY calories DESC" │
│                                                                 │
│ 5. ANALYST (Second Attempt):                                    │
│    └─ Executes corrected SQL → Success → Returns results       │
│                                                                 │
│ 6. FINAL RESULT:                                                │
│    └─ {"ok": true, "data": "[results]",                        │
│        "corrected_sql": "SELECT name, calories...",             │
│        "original_sql": "SELECT * FROM nutrients..."}           │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Key Features

- **One-Try Retry**: Automatic SQL correction with single retry attempt
- **Full Error Stack**: Complete MySQL error information in results
- **SQL Visibility**: Shows both original and corrected SQL
- **Context-Aware**: AI gets error context for better corrections
- **Robust Fallbacks**: Multiple fallback mechanisms for different failure types
- **State Tracking**: Tracks retry attempts and error context
- **Nutrition-Specific**: Enhanced prompts for nutrition domain
