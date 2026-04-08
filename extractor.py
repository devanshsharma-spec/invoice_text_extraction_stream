import os
import json
from google.cloud import documentai_v1 as documentai
from google.api_core.client_options import ClientOptions
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# OpenAI client
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Set Google credentials
if os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

# Document AI config
PROJECT_ID = "moonlit-watch-489707-k2"
LOCATION = "us"
PROCESSOR_ID = "c707ee86f8fc8e7e"

# Document AI client
opts = ClientOptions(api_endpoint=f"{LOCATION}-documentai.googleapis.com")
docai_client = documentai.DocumentProcessorServiceClient(client_options=opts)


def extract_structured_with_docai(file_path):
    """Extract structured invoice data with confidence scores using Document AI Invoice Parser"""
    
    name = docai_client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)
    
    with open(file_path, "rb") as f:
        file_content = f.read()
    
    ext = file_path.split(".")[-1].lower()
    mime_map = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg"
    }
    
    raw_document = documentai.RawDocument(
        content=file_content,
        mime_type=mime_map.get(ext, "application/pdf")
    )
    
    request = documentai.ProcessRequest(
        name=name,
        raw_document=raw_document
    )
    
    result = docai_client.process_document(request=request)
    document = result.document
    
    # Extract structured data with confidence scores
    invoice_data = {
        "raw_text": document.text,
        "entities": {},
        "line_items": [],
        "confidence_scores": []
    }
    
    # Extract entities (key-value pairs) with confidence scores
    for entity in document.entities:
        confidence = round(entity.confidence, 4)
        invoice_data["confidence_scores"].append(confidence)
        
        # Get normalized value if available
        normalized_value = entity.mention_text
        if entity.normalized_value:
            if entity.normalized_value.text:
                normalized_value = entity.normalized_value.text
            elif entity.normalized_value.date_value:
                date_val = entity.normalized_value.date_value
                normalized_value = f"{date_val.year}-{date_val.month:02d}-{date_val.day:02d}"
            elif entity.normalized_value.money_value:
                money_val = entity.normalized_value.money_value
                normalized_value = money_val.units + (money_val.nanos / 1e9)
        
        # Store entity with confidence
        invoice_data["entities"][entity.type_] = {
            "value": normalized_value,
            "confidence": confidence
        }
        
        # Extract line items (nested entities)
        if entity.type_ == "line_item":
            line_item = {
                "confidence": confidence,
                "properties": {}
            }
            
            for prop in entity.properties:
                prop_confidence = round(prop.confidence, 4)
                invoice_data["confidence_scores"].append(prop_confidence)
                line_item["properties"][prop.type_] = {
                    "value": prop.mention_text,
                    "confidence": prop_confidence
                }
            
            invoice_data["line_items"].append(line_item)
    
    # Calculate overall confidence
    if invoice_data["confidence_scores"]:
        invoice_data["overall_confidence"] = round(
            sum(invoice_data["confidence_scores"]) / len(invoice_data["confidence_scores"]), 
            4
        )
    else:
        invoice_data["overall_confidence"] = 0.0
    
    return invoice_data


def structure_with_openai(structured_data):
    """Use OpenAI to structure the Document AI extracted data into clean JSON"""

    prompt = f"""
You are given structured invoice data extracted by Document AI with confidence scores.
Your task is to organize this data into a clean, standardized JSON format AND map each line item to relevant canonical fact IDs for rules validation.

Document AI Extracted Data:
{json.dumps(structured_data, indent=2)}

Return ONLY a clean JSON object with this structure:
{{
  "invoice_id": "string or null",
  "PO_number": "string or null",
  "invoice_date": "YYYY-MM-DD or null",
  "due_date": "YYYY-MM-DD or null",
  "supplier": {{
    "name": "string or null",
    "address": "string or null",
    "city": "string or null",
    "state": "string or null",
    "zip": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "fax": "string or null",
    "tax_id": "string or null"
  }},
  "customer": {{
    "name": "string or null",
    "address": "string or null",
    "city": "string or null",
    "state": "string or null",
    "zip": "string or null",
    "contact_person": "string or null",
    "email": "string or null",
    "phone": "string or null"
  }},
  "project": {{
    "name": "string or null",
    "number": "string or null",
    "phase": "string or null",
    "description": "string or null"
  }},
  "amounts": {{
    "subtotal": number or null,
    "tax": number or null,
    "total": number or null,
    "currency": "string or null"
  }},
  "line_items": [
    {{
      "date": "YYYY-MM-DD or null",
      "person": "string or null",
      "abbreviation": "string or null",
      "description": "full detailed description",
      "hours": number or null,
      "quantity": number or null,
      "unit": "string or null",
      "rate": number or null,
      "unit_price": number or null,
      "amount": number or null,
      "fact_ids": ["array of applicable FACT_ IDs"],
      "facts": {{
        "FACT_ID": "extracted value or null"
      }}
    }}
  ],
  "additional_fields": {{}},
  "extraction_confidence": number
}}

CRITICAL RULES:
1. Map Document AI entities to the appropriate fields (e.g., "invoice_id" → invoice_id, "supplier_name" → supplier.name)
2. Extract EVERY line item from the Document AI data, even if no amount is shown
3. Include ALL activities: emails, phone calls, meetings, court attendance, etc.
4. Convert dates to YYYY-MM-DD format
5. Convert amounts to numbers (remove currency symbols)
6. Use the "overall_confidence" from Document AI as "extraction_confidence"
7. If Document AI didn't extract certain fields, check the raw_text and extract them
8. Add any unique fields to "additional_fields" (exclude page numbers or metadata)
9. Return valid JSON only, no markdown

FACT EXTRACTION RULES (CRITICAL):
For EACH line item, you MUST:
1. Identify which canonical fact IDs apply based on the line item content
2. Add those fact IDs to the "fact_ids" array
3. Extract the actual values for each fact and add to the "facts" object
4. Use ONLY fact IDs from the canonical list below - DO NOT create new ones
5. Set fact value to null if the information is not available in the line item

CANONICAL FACT ID LIST (UPPER_SNAKE_CASE with FACT_ prefix):

TIMEKEEPER & STAFFING:
- FACT_TIMEKEEPER_ROLE (e.g., "Partner", "Senior Associate", "Paralegal")
- FACT_TIMEKEEPER_HOURLY_RATE (number)
- FACT_TIMEKEEPER_IS_APPROVED (boolean or null)
- FACT_ASSOCIATE_YEARS_EXPERIENCE (number or null)
- FACT_PARTNER_HOURS_PCT (percentage or null)
- FACT_NON_PARTNER_HOURS_PCT (percentage or null)
- FACT_MATTER_STAFFING_CHANGE_TYPE (string or null)

TIMEKEEPING:
- FACT_TIME_ENTRY_HOURS_PER_DAY (number - total hours billed that day)
- FACT_TIME_ENTRY_INCREMENT (number - billing increment, e.g., 0.1, 0.25)
- FACT_TIME_ENTRY_IS_BLOCK_BILLED (boolean)
- FACT_TIME_ENTRY_IS_VAGUE (boolean - is description vague?)
- FACT_TIME_ENTRY_TASK_TYPE (e.g., "Legal Research", "Client Meeting", "Document Review")

INVOICES & EBILLING:
- FACT_INVOICE_SUBMISSION_DAYS_AFTER_MONTH_END (number)
- FACT_INVOICE_SUBMISSION_DAYS_AFTER_MATTER_CLOSE (number)
- FACT_INVOICE_FORMAT (string)
- FACT_INVOICE_FIELDS_PRESENT (array of field names)
- FACT_ACCRUAL_SUBMISSION_BUSINESS_DAY (number)

EXPENSES & DISBURSEMENTS:
- FACT_EXPENSE_AMOUNT (number)
- FACT_EXPENSE_RECEIPT_ATTACHED (boolean)
- FACT_THIRD_PARTY_COST_MARKED_UP (boolean)
- FACT_VENDOR_PREAPPROVAL_OBTAINED (boolean or null)

TRAVEL - GENERAL:
- FACT_TRAVEL_PREAPPROVAL_OBTAINED (boolean or null)
- FACT_TRAVEL_WRITTEN_APPROVAL_OBTAINED (boolean or null)
- FACT_TRAVEL_ADVANCE_BOOKING_DAYS (number)
- FACT_TRAVEL_TYPE ("Domestic" | "International")
- FACT_TRAVEL_SITE_IS_COMPANY_SITE (boolean)

AIRFARE:
- FACT_AIRFARE_CLASS ("Economy" | "Premium Economy" | "Business" | "First")
- FACT_AIRFARE_UPGRADE_AMOUNT (number)
- FACT_AIRFARE_ROUNDTRIP_COST (number)
- FACT_FLIGHT_DURATION_HOURS (number)
- FACT_OVERNIGHT_STAY (boolean)
- FACT_CANCELLATION_FEE_CAUSE ("Company" | "Attorney")

HOTEL & LODGING:
- FACT_HOTEL_NIGHTLY_RATE (number)
- FACT_HOTEL_MARKET_TYPE ("Standard" | "High-Cost")
- FACT_HOTEL_PROPERTY_TYPE ("Standard" | "Luxury" | "Boutique" | "Resort")
- FACT_HOTEL_PERSONAL_EXPENSE_TYPE (string)
- FACT_HOTEL_EARLY_LATE_FEE_BILLED (boolean)

MEALS:
- FACT_MEAL_TYPE ("Breakfast" | "Lunch" | "Dinner" | "Working")
- FACT_MEAL_AMOUNT (number)
- FACT_MEAL_INCLUDES_ALCOHOL (boolean)
- FACT_MEAL_FOR_NON_COMPANY_PERSON (boolean)
- FACT_MEAL_CONTEXT ("Overnight Travel" | "Company-Mandated Meeting" | "Other")

GROUND TRANSPORT:
- FACT_GROUND_TRANSPORT_TYPE (e.g., "Taxi", "Uber", "Rental Car", "Mileage")
- FACT_PARKING_DAILY_AMOUNT (number)
- FACT_MILEAGE_RATE_PER_MILE (number)
- FACT_PARKING_IS_ROUTINE_OFFICE (boolean)

COMMUNICATIONS:
- FACT_MOBILE_CHARGE_TYPE ("Domestic" | "International Roaming")
- FACT_INTL_ROAMING_DAILY_AMOUNT (number)
- FACT_CONFERENCE_PLATFORM_CHARGE (number)

TECHNOLOGY & AI:
- FACT_AI_TOOL_IS_PUBLIC_FACING (boolean)
- FACT_AI_TOOL_DISCLOSED_TO_CLIENT (boolean)
- FACT_AI_OUTPUT_ATTORNEY_REVIEWED (boolean)
- FACT_AI_PLATFORM_CHARGE_BILLED (boolean)
- FACT_MATTER_IS_HIGHLY_SENSITIVE (boolean)

DATA & SECURITY:
- FACT_BREACH_NOTIFICATION_HOURS (number)
- FACT_DATA_STORED_OUTSIDE_US (boolean)

DISCOVERY & LITIGATION:
- FACT_LITIGATION_HOLD_PLAN_DAYS (number)
- FACT_EDISCOVERY_PROJECT_AMOUNT (number)
- FACT_EDISCOVERY_COMPETITIVE_BIDS (number)

AUDIT & RECORDS:
- FACT_AUDIT_LETTER_PARTNER_HOURS (number)
- FACT_AUDIT_LETTER_LEGAL_ASSISTANT_HOURS (number)
- FACT_RECORD_RETENTION_YEARS (number)
- FACT_AUDIT_RESPONSE_BUSINESS_DAYS (number)

CONFIDENTIALITY:
- FACT_COMPANY_NAME_USED_IN_MARKETING (boolean)

EXAMPLE LINE ITEM WITH FACTS:
{{
  "date": "2025-07-16",
  "person": "Thomas G. Reeves",
  "abbreviation": "TGR",
  "description": "Legal research on contract law precedents",
  "hours": 9.2,
  "quantity": null,
  "unit": null,
  "rate": 460,
  "unit_price": null,
  "amount": 4232,
  "fact_ids": [
    "FACT_TIMEKEEPER_ROLE",
    "FACT_TIMEKEEPER_HOURLY_RATE",
    "FACT_TIME_ENTRY_HOURS_PER_DAY",
    "FACT_TIME_ENTRY_INCREMENT",
    "FACT_TIME_ENTRY_IS_BLOCK_BILLED",
    "FACT_TIME_ENTRY_IS_VAGUE",
    "FACT_TIME_ENTRY_TASK_TYPE"
  ],
  "facts": {{
    "FACT_TIMEKEEPER_ROLE": "Mid-Level Associate",
    "FACT_TIMEKEEPER_HOURLY_RATE": 460,
    "FACT_TIME_ENTRY_HOURS_PER_DAY": 9.2,
    "FACT_TIME_ENTRY_INCREMENT": 0.1,
    "FACT_TIME_ENTRY_IS_BLOCK_BILLED": false,
    "FACT_TIME_ENTRY_IS_VAGUE": false,
    "FACT_TIME_ENTRY_TASK_TYPE": "Legal Research"
  }}
}}

Common Document AI entity mappings:
- invoice_id → invoice_id
- purchase_order_number → PO_number
- invoice_date → invoice_date
- due_date → due_date
- supplier_name → supplier.name
- supplier_address → supplier.address
- receiver_name → customer.name
- receiver_address → customer.address
- total_amount → amounts.total
- net_amount → amounts.subtotal
- total_tax_amount → amounts.tax
- currency → amounts.currency
- line_item → line_items array
"""

    response = openai_client.chat.completions.create(
        model="gpt-4o",
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "You structure Document AI extracted invoice data into a standardized JSON format. Preserve all extracted information and confidence scores."},
            {"role": "user", "content": prompt}
        ],
    )

    return json.loads(response.choices[0].message.content)



def process_single_file(file_path, output_folder, save_text=True):
    """Process a single document file"""
    
    os.makedirs(output_folder, exist_ok=True)
    
    if not os.path.isfile(file_path):
        print(f"Error: File not found: {file_path}")
        return
    
    ext = file_path.lower().split(".")[-1]
    if ext not in ["pdf", "png", "jpg", "jpeg"]:
        print(f"Error: Unsupported format. Use pdf, png, jpg, or jpeg")
        return
    
    try:
        filename = os.path.basename(file_path)
        print(f"Processing {filename}...")
        
        # Step 1: Extract structured data with confidence from Document AI
        structured_data = extract_structured_with_docai(file_path)
        
        # Step 2: Structure with OpenAI
        final_data = structure_with_openai(structured_data)
        
        # Save structured JSON
        output_file = os.path.join(
            output_folder,
            os.path.splitext(filename)[0] + ".json"
        )
        
        with open(output_file, "w") as f:
            json.dump(final_data, f, indent=2)
        
        print(f"✓ Saved JSON to {output_file}")
        
        # Optionally save extracted text
        if save_text:
            text_output_folder = os.path.join(output_folder, "extracted_text")
            os.makedirs(text_output_folder, exist_ok=True)
            
            text_file = os.path.join(
                text_output_folder,
                os.path.splitext(filename)[0] + ".txt"
            )
            with open(text_file, "w", encoding="utf-8") as f:
                f.write(structured_data.get("raw_text", ""))
            print(f"✓ Saved text to {text_file}")
        
        print()
        
    except Exception as e:
        print(f"✗ Error: {str(e)}\n")


def process_folder(input_folder, output_folder, text_output_folder=None):
    """Process all documents in folder"""
    
    os.makedirs(output_folder, exist_ok=True)
    if text_output_folder:
        os.makedirs(text_output_folder, exist_ok=True)
    
    for file in os.listdir(input_folder):
        path = os.path.join(input_folder, file)
        
        if not os.path.isfile(path):
            continue
        
        ext = file.lower().split(".")[-1]
        if ext not in ["pdf", "png", "jpg", "jpeg"]:
            continue
        
        try:
            print(f"Processing {file}...")
            
            # Step 1: Extract structured data with confidence from Document AI
            structured_data = extract_structured_with_docai(path)
            
            # Step 2: Structure with OpenAI
            final_data = structure_with_openai(structured_data)
            
            # Save structured JSON
            output_file = os.path.join(
                output_folder,
                os.path.splitext(file)[0] + ".json"
            )
            
            with open(output_file, "w") as f:
                json.dump(final_data, f, indent=2)
            
            print(f"✓ Saved JSON to {output_file}")
            
            # Optionally save extracted text
            if text_output_folder:
                text_file = os.path.join(
                    text_output_folder,
                    os.path.splitext(file)[0] + ".txt"
                )
                with open(text_file, "w", encoding="utf-8") as f:
                    f.write(structured_data.get("raw_text", ""))
                print(f"✓ Saved text to {text_file}")
            
            print()
            
        except Exception as e:
            print(f"✗ Error {file}: {str(e)}\n")


if __name__ == "__main__":

    # Load config
    with open("config.json", "r") as f:
        config = json.load(f)

    INPUT_FOLDER = config["input_folder"]
    OUTPUT_FOLDER = config["output_folder"]
    TEXT_OUTPUT_FOLDER = os.path.join(OUTPUT_FOLDER, "extracted_text")

    # # For single file processing:
    # IMAGE_PATH = "Generated_invoices_PO_number/ex3/invoice_1.png"
    # OUTPUT_FOLDER = "check"
    # process_single_file(IMAGE_PATH, OUTPUT_FOLDER)

    #For folder processing:
    print("Using Document AI for text extraction + OpenAI for structuring\n")
    for i in range(1, 11):
        if i == 5:
            continue
        print(f"Input folder: {INPUT_FOLDER}/ex{i}")
        print(f"Output folder: {OUTPUT_FOLDER}/ex{i}")
        print(f"Extracted Text: {TEXT_OUTPUT_FOLDER}/ex{i}")
        process_folder(f"{INPUT_FOLDER}/ex{i}", f"{OUTPUT_FOLDER}/ex{i}", f"{TEXT_OUTPUT_FOLDER}/ex{i}")
    print(f"Done! Results saved to {OUTPUT_FOLDER}/")


# ── LEDES Invoice Extraction ─────────────────────────────────────────────────

def extract_text_from_pdf(pdf_path):
    """Extract raw text from PDF using pdfplumber"""
    try:
        import pdfplumber
        text = ""
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    except ImportError:
        raise ImportError("Please install pdfplumber: pip install pdfplumber")


def parse_ledes_file(ledes_path):
    """
    Parse .ledes file and extract line items.
    Expects LEDES 1998B format with 24 pipe-delimited fields, but handles variations flexibly.
    
    LEDES 1998B 24-field format:
    0: INVOICE_DATE
    1: INVOICE_NUMBER
    2: CLIENT_ID
    3: LAW_FIRM_MATTER_ID
    4: INVOICE_TOTAL
    5: BILLING_START_DATE
    6: BILLING_END_DATE
    7: INVOICE_DESCRIPTION
    8: LINE_ITEM_NUMBER
    9: EXP/FEE/INV_ADJ_TYPE
    10: LINE_ITEM_NUMBER_OF_UNITS
    11: LINE_ITEM_ADJUSTMENT_AMOUNT
    12: LINE_ITEM_TOTAL
    13: LINE_ITEM_DATE
    14: LINE_ITEM_TASK_CODE
    15: LINE_ITEM_EXPENSE_CODE
    16: LINE_ITEM_ACTIVITY_CODE
    17: TIMEKEEPER_ID
    18: LINE_ITEM_DESCRIPTION
    19: LAW_FIRM_ID
    20: LINE_ITEM_UNIT_COST
    21: TIMEKEEPER_NAME
    22: TIMEKEEPER_CLASSIFICATION
    23: CLIENT_MATTER_ID
    """
    line_items = []
    invoice_header = {}
    
    with open(ledes_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    
    for line_num, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        
        # Split by pipe delimiter
        fields = [f.strip() for f in line.split("|")]
        
        # Skip lines with too few fields (likely headers or malformed)
        if len(fields) < 8:
            continue
        
        try:
            # Extract invoice header info (same for all lines)
            if not invoice_header:
                invoice_header = {
                    "invoice_date": fields[0] if len(fields) > 0 and fields[0] else None,
                    "invoice_number": fields[1] if len(fields) > 1 and fields[1] else None,
                    "client_id": fields[2] if len(fields) > 2 and fields[2] else None,
                    "law_firm_matter_id": fields[3] if len(fields) > 3 and fields[3] else None,
                    "invoice_total": float(fields[4]) if len(fields) > 4 and fields[4] else None,
                    "billing_start_date": fields[5] if len(fields) > 5 and fields[5] else None,
                    "billing_end_date": fields[6] if len(fields) > 6 and fields[6] else None,
                    "invoice_description": fields[7] if len(fields) > 7 and fields[7] else None,
                }
            
            # Parse line item (fields 8-23)
            line_item = {
                "line_number": fields[8] if len(fields) > 8 and fields[8] else None,
                "exp_fee_type": fields[9] if len(fields) > 9 and fields[9] else None,
                "hours": float(fields[10]) if len(fields) > 10 and fields[10] else None,
                "adjustment_amount": float(fields[11]) if len(fields) > 11 and fields[11] else None,
                "amount": float(fields[12]) if len(fields) > 12 and fields[12] else None,
                "date": fields[13] if len(fields) > 13 and fields[13] else None,
                "task_code": fields[14] if len(fields) > 14 and fields[14] else None,
                "expense_code": fields[15] if len(fields) > 15 and fields[15] else None,
                "activity_code": fields[16] if len(fields) > 16 and fields[16] else None,
                "timekeeper_id": fields[17] if len(fields) > 17 and fields[17] else None,
                "description": fields[18] if len(fields) > 18 and fields[18] else None,
                "law_firm_id": fields[19] if len(fields) > 19 and fields[19] else None,
                "rate": float(fields[20]) if len(fields) > 20 and fields[20] else None,
                "person": fields[21] if len(fields) > 21 and fields[21] else None,
                "timekeeper_classification": fields[22] if len(fields) > 22 and fields[22] else None,
                "client_matter_id": fields[23] if len(fields) > 23 and fields[23] else None,
            }
            
            line_items.append(line_item)
            
        except (ValueError, IndexError) as e:
            # Skip malformed lines but continue processing
            continue
    
    return {"header": invoice_header, "line_items": line_items}


def extract_ledes_invoice(pdf_path, ledes_path):
    """
    Extract data from LEDES invoice (PDF + .ledes file) and structure with OpenAI.
    Does NOT use Document AI - extracts directly from PDF and LEDES file.
    """
    
    # Step 1: Extract text from PDF
    pdf_text = extract_text_from_pdf(pdf_path)
    
    # Step 2: Parse LEDES file (returns dict with 'header' and 'line_items')
    ledes_data = parse_ledes_file(ledes_path)
    
    # Step 3: Combine data
    combined_data = {
        "pdf_text": pdf_text,
        "ledes_header": ledes_data.get("header", {}),
        "ledes_line_items": ledes_data.get("line_items", []),
        "source": "ledes"
    }
    
    # Step 4: Structure with OpenAI
    return structure_ledes_with_openai(combined_data)


def structure_ledes_with_openai(combined_data):
    """Use OpenAI to structure LEDES invoice data into standardized JSON format"""
    
    prompt = f"""
You are given invoice data from a LEDES 1998B format invoice consisting of:
1. PDF text content (header information, supplier/customer details)
2. LEDES header data (invoice-level information)
3. LEDES line items (structured billing data with 24 fields per line)

Your task is to organize this data into a clean, standardized JSON format AND map each line item to relevant canonical fact IDs for rules validation.

LEDES Invoice Data:
{json.dumps(combined_data, indent=2)}

Return ONLY a clean JSON object with this structure:
{{
  "invoice_id": "string or null",
  "PO_number": "string or null",
  "invoice_date": "YYYY-MM-DD or null",
  "due_date": "YYYY-MM-DD or null",
  "supplier": {{
    "name": "string or null",
    "address": "string or null",
    "city": "string or null",
    "state": "string or null",
    "zip": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "fax": "string or null",
    "tax_id": "string or null"
  }},
  "customer": {{
    "name": "string or null",
    "address": "string or null",
    "city": "string or null",
    "state": "string or null",
    "zip": "string or null",
    "contact_person": "string or null",
    "email": "string or null",
    "phone": "string or null"
  }},
  "project": {{
    "name": "string or null",
    "number": "string or null",
    "phase": "string or null",
    "description": "string or null"
  }},
  "amounts": {{
    "subtotal": number or null,
    "tax": number or null,
    "total": number or null,
    "currency": "string or null"
  }},
  "line_items": [
    {{
      "date": "YYYY-MM-DD or null",
      "person": "string or null",
      "abbreviation": "string or null",
      "description": "full detailed description",
      "hours": number or null,
      "quantity": number or null,
      "unit": "string or null",
      "rate": number or null,
      "unit_price": number or null,
      "amount": number or null,
      "timekeeper_id": "string or null",
      "expense_fee_code": "string or null",
      "fact_ids": ["array of applicable FACT_ IDs"],
      "facts": {{
        "FACT_ID": "extracted value or null"
      }}
    }}
  ],
  "additional_fields": {{}},
  "extraction_confidence": 1.0
}}

CRITICAL RULES:
1. Use LEDES header data for invoice_id, invoice_date, client info, and totals
2. Extract supplier/customer details from PDF text
3. Use LEDES line items for the line_items array - preserve ALL line items
4. Map LEDES fields properly:
   - person → person (TIMEKEEPER_NAME)
   - hours → hours (LINE_ITEM_NUMBER_OF_UNITS)
   - rate → rate (LINE_ITEM_UNIT_COST)
   - amount → amount (LINE_ITEM_TOTAL)
   - description → description (LINE_ITEM_DESCRIPTION)
   - date → date (LINE_ITEM_DATE)
   - timekeeper_id → timekeeper_id (TIMEKEEPER_ID)
   - timekeeper_classification → additional info (TIMEKEEPER_CLASSIFICATION)
   - task_code, expense_code, activity_code → additional fields
5. Convert dates to YYYY-MM-DD format (LEDES dates are typically YYYYMMDD)
6. Use invoice_total from LEDES header for amounts.total
7. Set extraction_confidence to 1.0 (LEDES is structured data)
8. Return valid JSON only, no markdown

FACT EXTRACTION RULES (CRITICAL):
For EACH line item, you MUST:
1. Identify which canonical fact IDs apply based on the line item content
2. Add those fact IDs to the "fact_ids" array
3. Extract the actual values for each fact and add to the "facts" object
4. Use ONLY fact IDs from the canonical list below - DO NOT create new ones
5. Set fact value to null if the information is not available in the line item

CANONICAL FACT ID LIST (UPPER_SNAKE_CASE with FACT_ prefix):

TIMEKEEPER & STAFFING:
- FACT_TIMEKEEPER_ROLE (e.g., "Partner", "Senior Associate", "Paralegal")
- FACT_TIMEKEEPER_HOURLY_RATE (number)
- FACT_TIMEKEEPER_IS_APPROVED (boolean or null)
- FACT_ASSOCIATE_YEARS_EXPERIENCE (number or null)
- FACT_PARTNER_HOURS_PCT (percentage or null)
- FACT_NON_PARTNER_HOURS_PCT (percentage or null)
- FACT_MATTER_STAFFING_CHANGE_TYPE (string or null)

TIMEKEEPING:
- FACT_TIME_ENTRY_HOURS_PER_DAY (number - total hours billed that day)
- FACT_TIME_ENTRY_INCREMENT (number - billing increment, e.g., 0.1, 0.25)
- FACT_TIME_ENTRY_IS_BLOCK_BILLED (boolean)
- FACT_TIME_ENTRY_IS_VAGUE (boolean - is description vague?)
- FACT_TIME_ENTRY_TASK_TYPE (e.g., "Legal Research", "Client Meeting", "Document Review")

INVOICES & EBILLING:
- FACT_INVOICE_SUBMISSION_DAYS_AFTER_MONTH_END (number)
- FACT_INVOICE_SUBMISSION_DAYS_AFTER_MATTER_CLOSE (number)
- FACT_INVOICE_FORMAT (string)
- FACT_INVOICE_FIELDS_PRESENT (array of field names)
- FACT_ACCRUAL_SUBMISSION_BUSINESS_DAY (number)

EXPENSES & DISBURSEMENTS:
- FACT_EXPENSE_AMOUNT (number)
- FACT_EXPENSE_RECEIPT_ATTACHED (boolean)
- FACT_THIRD_PARTY_COST_MARKED_UP (boolean)
- FACT_VENDOR_PREAPPROVAL_OBTAINED (boolean or null)

TRAVEL - GENERAL:
- FACT_TRAVEL_PREAPPROVAL_OBTAINED (boolean or null)
- FACT_TRAVEL_WRITTEN_APPROVAL_OBTAINED (boolean or null)
- FACT_TRAVEL_ADVANCE_BOOKING_DAYS (number)
- FACT_TRAVEL_TYPE ("Domestic" | "International")
- FACT_TRAVEL_SITE_IS_COMPANY_SITE (boolean)

AIRFARE:
- FACT_AIRFARE_CLASS ("Economy" | "Premium Economy" | "Business" | "First")
- FACT_AIRFARE_UPGRADE_AMOUNT (number)
- FACT_AIRFARE_ROUNDTRIP_COST (number)
- FACT_FLIGHT_DURATION_HOURS (number)
- FACT_OVERNIGHT_STAY (boolean)
- FACT_CANCELLATION_FEE_CAUSE ("Company" | "Attorney")

HOTEL & LODGING:
- FACT_HOTEL_NIGHTLY_RATE (number)
- FACT_HOTEL_MARKET_TYPE ("Standard" | "High-Cost")
- FACT_HOTEL_PROPERTY_TYPE ("Standard" | "Luxury" | "Boutique" | "Resort")
- FACT_HOTEL_PERSONAL_EXPENSE_TYPE (string)
- FACT_HOTEL_EARLY_LATE_FEE_BILLED (boolean)

MEALS:
- FACT_MEAL_TYPE ("Breakfast" | "Lunch" | "Dinner" | "Working")
- FACT_MEAL_AMOUNT (number)
- FACT_MEAL_INCLUDES_ALCOHOL (boolean)
- FACT_MEAL_FOR_NON_COMPANY_PERSON (boolean)
- FACT_MEAL_CONTEXT ("Overnight Travel" | "Company-Mandated Meeting" | "Other")

GROUND TRANSPORT:
- FACT_GROUND_TRANSPORT_TYPE (e.g., "Taxi", "Uber", "Rental Car", "Mileage")
- FACT_PARKING_DAILY_AMOUNT (number)
- FACT_MILEAGE_RATE_PER_MILE (number)
- FACT_PARKING_IS_ROUTINE_OFFICE (boolean)

COMMUNICATIONS:
- FACT_MOBILE_CHARGE_TYPE ("Domestic" | "International Roaming")
- FACT_INTL_ROAMING_DAILY_AMOUNT (number)
- FACT_CONFERENCE_PLATFORM_CHARGE (number)

TECHNOLOGY & AI:
- FACT_AI_TOOL_IS_PUBLIC_FACING (boolean)
- FACT_AI_TOOL_DISCLOSED_TO_CLIENT (boolean)
- FACT_AI_OUTPUT_ATTORNEY_REVIEWED (boolean)
- FACT_AI_PLATFORM_CHARGE_BILLED (boolean)
- FACT_MATTER_IS_HIGHLY_SENSITIVE (boolean)

DATA & SECURITY:
- FACT_BREACH_NOTIFICATION_HOURS (number)
- FACT_DATA_STORED_OUTSIDE_US (boolean)

DISCOVERY & LITIGATION:
- FACT_LITIGATION_HOLD_PLAN_DAYS (number)
- FACT_EDISCOVERY_PROJECT_AMOUNT (number)
- FACT_EDISCOVERY_COMPETITIVE_BIDS (number)

AUDIT & RECORDS:
- FACT_AUDIT_LETTER_PARTNER_HOURS (number)
- FACT_AUDIT_LETTER_LEGAL_ASSISTANT_HOURS (number)
- FACT_RECORD_RETENTION_YEARS (number)
- FACT_AUDIT_RESPONSE_BUSINESS_DAYS (number)

CONFIDENTIALITY:
- FACT_COMPANY_NAME_USED_IN_MARKETING (boolean)

EXAMPLE LINE ITEM WITH FACTS (from LEDES data):
{{
  "date": "2025-07-16",
  "person": "Thomas G. Reeves",
  "abbreviation": null,
  "timekeeper_id": "TGR001",
  "timekeeper_classification": "Associate",
  "task_code": "L100",
  "expense_code": null,
  "activity_code": "A101",
  "exp_fee_type": "F",
  "description": "Legal research on contract law precedents",
  "hours": 9.2,
  "quantity": null,
  "unit": null,
  "rate": 460,
  "unit_price": null,
  "amount": 4232,
  "adjustment_amount": 0,
  "fact_ids": [
    "FACT_TIMEKEEPER_ROLE",
    "FACT_TIMEKEEPER_HOURLY_RATE",
    "FACT_TIME_ENTRY_HOURS_PER_DAY",
    "FACT_TIME_ENTRY_INCREMENT",
    "FACT_TIME_ENTRY_IS_BLOCK_BILLED",
    "FACT_TIME_ENTRY_IS_VAGUE",
    "FACT_TIME_ENTRY_TASK_TYPE"
  ],
  "facts": {{
    "FACT_TIMEKEEPER_ROLE": "Associate",
    "FACT_TIMEKEEPER_HOURLY_RATE": 460,
    "FACT_TIME_ENTRY_HOURS_PER_DAY": 9.2,
    "FACT_TIME_ENTRY_INCREMENT": 0.1,
    "FACT_TIME_ENTRY_IS_BLOCK_BILLED": false,
    "FACT_TIME_ENTRY_IS_VAGUE": false,
    "FACT_TIME_ENTRY_TASK_TYPE": "Legal Research"
  }}
}}

LEDES DATE FORMAT NOTE:
- LEDES dates are typically in YYYYMMDD format (e.g., "20250716")
- Convert these to YYYY-MM-DD format (e.g., "2025-07-16")
"""

    response = openai_client.chat.completions.create(
        model="gpt-4o",
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "You structure LEDES invoice data into a standardized JSON format. Preserve all extracted information from both PDF and LEDES file."},
            {"role": "user", "content": prompt}
        ],
    )

    return json.loads(response.choices[0].message.content)
