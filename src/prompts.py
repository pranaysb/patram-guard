"""OCR 3.0 Prompt Templates for Patram 1.5 (Track 3: Zero Silent Errors).

Uses three deliberately distinct prompt formulations:
1. PRIMARY_JSON_PROMPT: Structured extraction with explicit schema & abstention instruction.
2. VERIFY_MARKDOWN_PROMPT: Full-page OCR 3.0 Markdown parsing (different output representation
   to expose brittle single-pass hallucinations).
3. VERIFY_AUDIT_PROMPT: Independent skeptical double-check pass returning only high-stakes
   fields in JSON, explicitly allowed to return null when uncertain.
"""

PRIMARY_JSON_PROMPT = """You are reading an Indian business document page image.
Extract the following fields into STRICT valid JSON only (no extra prose, no markdown fences).
If any field is missing, unreadable, blurred, cropped, or uncertain, return null for that field and add its exact key name to "abstained_fields". Do NOT guess or fabricate values.

Required JSON schema:
{
  "doc_type": "tax_invoice | purchase_order | delivery_challan | utility_bill | receipt | blank | unknown",
  "vendor_name": "string or null",
  "gstin": "15-character Indian GSTIN string or null",
  "invoice_number": "string or null",
  "invoice_date": "YYYY-MM-DD or original date string or null",
  "currency": "INR or null",
  "subtotal": number or null,
  "cgst": number or null,
  "sgst": number or null,
  "igst": number or null,
  "total_amount": number or null,
  "line_items": [
    {"description": "string", "qty": number, "unit_price": number, "amount": number}
  ],
  "abstained_fields": ["list of field names you could not read reliably"]
}

Rules:
- Read numbers directly from the image. If intra-state tax (CGST/SGST) is shown and IGST is absent, set igst to 0.0. If inter-state tax (IGST) is shown and CGST/SGST are absent, set cgst and sgst to 0.0.
- Preserve every digit of the GSTIN carefully.
- If the page is blurred, cut off, or not a readable invoice, abstain on unreadable fields.
"""

NAIVE_BASELINE_PROMPT = """Extract the following fields from this document image as JSON:
doc_type, vendor_name, gstin, invoice_number, invoice_date, currency, subtotal, cgst, sgst, igst, total_amount, line_items.
Return valid JSON only.
"""

VERIFY_MARKDOWN_PROMPT = """Transcribe all visible text, headers, tables, GSTIN numbers, dates, and tax totals from this document image into clean Markdown. Preserve exact digits and characters. Do not infer missing or illegible text; write [ILLEGIBLE] if unreadable."""

VERIFY_AUDIT_PROMPT = """Independently audit this Indian document image and extract ONLY the following verification fields in strict JSON.
Be conservative: if a single digit or letter is ambiguous, blurred, or missing, return null and list the field in "abstained_fields".

{
  "doc_type": "tax_invoice | purchase_order | delivery_challan | utility_bill | receipt | blank | unknown",
  "vendor_name": "string or null",
  "gstin": "string or null",
  "invoice_number": "string or null",
  "invoice_date": "string or null",
  "subtotal": number or null,
  "cgst": number or null,
  "sgst": number or null,
  "igst": number or null,
  "total_amount": number or null,
  "abstained_fields": ["list of uncertain fields"]
}
"""
