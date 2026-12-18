# Three prompt strategies

The exact prompt strings used by the application are in `backend/prompts.py`.

| Prompt | Main goal | Expected output emphasis |
|---|---|---|
| Identification | Detect visible elements | Labels, shapes, symbols and objects |
| Relationships | Understand structure | Nodes, edges, arrow direction and branches |
| Complete | Explain the whole visual | Description, components, relationships, steps and uncertainty |

For a fair comparison, run all three prompts against the same five images using the same model and record observed results in `tests/test_results_template.csv`. Do not claim one prompt is better without comparing actual outputs.
