# To test locally on

from supervisor_graph import build_graph
app = build_graph()
result = app.invoke({"user_input": "test", "proposed_sql": "SELECT 1"})