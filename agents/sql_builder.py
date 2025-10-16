import json
import os
from typing import Optional, Dict
#from langchain_core.utils.logging import get_logger
from langsmith import traceable, trace 
from agents.analyst_agent import get_schema_sync
import logging
from langchain_core.tools import tool


# Set up logging to show in LangSmith
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@traceable(run_type="tool")
def build_sql_from_nl(user_input: str, model: Optional[str] = None, error_context: Optional[Dict] = None) -> str:
    """Build a parameterized, safe SELECT-only SQL from natural language using an LLM if configured.

    - Pulls live schema via MCP to ground the prompt
    - Requires SELECT-only, no mutations, no semicolons, no comments
    - If no OPENAI_API_KEY or model provided, returns an empty string so caller can handle
    """

    logger.info(f"DEBUG: Input received: '{user_input}'")
    logger.info(f"DEBUG: Model parameter: {model}")
    
    schema_result = get_schema_sync()
    logger.info(f"DEBUG: Schema result: {schema_result}")
    schema_text = ""
    if schema_result.get("ok") and schema_result.get("data"):
        try:
            schema_text = schema_result["data"]
        except Exception:
            schema_text = str(schema_result["data"])

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return ""

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        chosen_model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        system = """You are an expert SQL analyst specializing in nutrition data analysis. You work with a comprehensive nutrition database containing detailed nutritional information for thousands of foods.

DATABASE CONTEXT:
- Table: 'nutrients' - Contains nutritional data for various foods
- All nutritional values are per 100g serving unless specified
- Values may be stored as text (e.g., "25.5 mg") or numbers
- Some fields may contain "0" or empty values for missing data
- Field names use underscores (e.g., vitamin_c, total_fat)

SQL REQUIREMENTS:
- Generate ONLY SELECT queries - no INSERT, UPDATE, DELETE, or DDL
- Use proper MySQL syntax
- Include LIMIT clauses for large result sets (default: 20 rows)
- Use ORDER BY for ranking/sorting queries
- Handle text fields that contain numeric values (use CAST or +0 for numeric operations)
- Use LIKE for partial text matches in food names
- Never include semicolons, comments, or multiple statements

NUTRITION-SPECIFIC GUIDANCE:
- Calories: Energy content in kcal
- Macronutrients: protein, carbohydrate, fat (in grams)
- Vitamins: vitamin_a, vitamin_c, vitamin_d, vitamin_e, vitamin_k, vitamin_b6, vitamin_b12, etc.
- Minerals: calcium, iron, potassium, sodium, magnesium, phosphorous, selenium, zinc, copper, manganese
- Amino acids: alanine, arginine, aspartic_acid, cystine, glutamic_acid, glycine, histidine, isoleucine, leucine, lysine, methionine, phenylalanine, proline, serine, threonine, tryptophan, tyrosine, valine
- Fatty acids: saturated_fatty_acids, monounsaturated_fatty_acids, polyunsaturated_fatty_acids
- Other nutrients: fiber, sugars, water, alcohol, caffeine, ash

COMMON QUERY PATTERNS:
- "high/low [nutrient] foods" → ORDER BY [nutrient] DESC/ASC
- "foods with [range] calories" → WHERE calories BETWEEN X AND Y
- "foods containing [text]" → WHERE name LIKE '%text%'
- "top 10 [nutrient]" → ORDER BY [nutrient] DESC LIMIT 10
- "foods rich in [nutrient]" → WHERE [nutrient] > threshold ORDER BY [nutrient] DESC

NUTRITION THRESHOLDS (per 100g):
- High protein: >20g
- High fiber: >5g
- High calories: >300 kcal
- High vitamin C: >50mg
- High calcium: >200mg
- High iron: >5mg
- Low sodium: <100mg
- Low sugar: <5g

Return ONLY the SQL query text, no explanations."""
        # Build the prompt with optional error context
        prompt_parts = [
            f"Schema (MySQL DESCRIBE output style as JSON-like):\n{schema_text}\n",
            f"User request: {user_input}\n"
        ]
        
        # Add error context if provided (for retry scenarios)
        if error_context:
            prompt_parts.append(
                f"PREVIOUS ATTEMPT FAILED:\n"
                f"Original SQL: {error_context.get('original_sql', '')}\n"
                f"Error: {error_context.get('error_message', '')}\n"
                f"Please fix the SQL syntax error and return a corrected query.\n"
            )
        
        prompt_parts.append("Return ONLY the SQL text.")
        prompt = "\n".join(prompt_parts)
        resp = client.chat.completions.create(
        model=chosen_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        )
        text = resp.choices[0].message.content.strip()
        # Basic guardrails
        if not text.lower().startswith("select"):
            return ""
        if ";" in text:
            text = text.split(";")[0]
        return text
    except Exception as e:
        print(f"DEBUG: OpenAI API error: {e}")
        return ""


