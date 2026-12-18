import json
from google import genai
from google.genai import types
from backend.config import GEMINI_API_KEY, GEMINI_MODEL
from backend.prompts import get_prompt
from backend.schemas import AnalysisResult
from backend.validation import apply_validation_rules

def analyze_image(image_bytes: bytes, mime_type: str, prompt_type: str = "complete") -> AnalysisResult:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured. Add it to your .env file.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = get_prompt(prompt_type) + """
Return only valid JSON matching this structure:
{
  "image_type": "string",
  "description": "string",
  "components": [{"id":"string","label":"string","type":"string","description":"string or null","confidence":"high|medium|low"}],
  "relationships": [{"source":"component id","target":"component id","type":"string","label":"string or null","confidence":"high|medium|low"}],
  "steps": ["string"],
  "observations": ["string"],
  "uncertainties": ["string"],
  "limitations": ["string"],
  "flags": [{"category":"unreadable_text|uncertain_arrow|missing_connection|potentially_incorrect","severity":"high|medium|low","source":"model","target_id":"component id or source -> target or null","message":"string"}]
}
Use empty arrays when a field has no items. Use component IDs consistently.
Assign honest confidence ("high", "medium", or "low") to every component and relationship—never default all items to "high" if any label, arrow, or meaning is blurry, overlapping, or inferred. Do not treat confidence as a calibrated probability.
"""
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt
        ],
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )
    raw = response.text or ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini returned invalid JSON: {raw[:500]}") from exc
    result = AnalysisResult.model_validate(payload)
    return apply_validation_rules(result)
