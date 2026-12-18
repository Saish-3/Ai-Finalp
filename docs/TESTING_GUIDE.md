# Testing guide

Use all five images in `tests/test_images/`. Run each image in all three prompt modes for a prompt comparison (15 runs). For minimum assignment evidence, retain at least one interpretation per image and record the prompt mode.

Evaluate separately:
- Component recall = correctly identified expected components / total expected components × 100.
- Relationship accuracy = correctly identified relationships / total expected relationships × 100.
- Explanation quality: rate clarity and completeness from 1–5.
- Hallucinations: count unsupported labels or edges.
- Uncertainty handling: did the model flag unreadable or ambiguous areas?

Manually verify all outputs. A model response is not ground truth.
