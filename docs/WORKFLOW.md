# VisioAI workflow

```mermaid
flowchart TD
    A[User uploads PNG/JPEG] --> B[Streamlit frontend]
    B --> C[FastAPI /analyze endpoint]
    C --> D[Validate size and image content]
    D --> E[Select one of three prompts]
    E --> F[Gemini vision model]
    F --> G[Parse JSON response]
    G --> H[Pydantic schema validation]
    H --> I[Save analysis in SQLite]
    I --> J[Generate Markdown and PDF]
    J --> K[Display structured result and download links]
```

## Automation evidence to capture
1. Upload an image in Streamlit.
2. Show the selected prompt mode.
3. Show generated component and relationship tables.
4. Show a new row in Recent analysis history.
5. Open generated PDF and Markdown files in `outputs/`.
