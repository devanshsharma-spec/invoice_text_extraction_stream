import os
import json
from google.cloud import documentai_v1 as documentai
from google.api_core.client_options import ClientOptions
from dotenv import load_dotenv

load_dotenv()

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


def extract_invoice_with_confidence(file_path):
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
        "entities": [],
        "key_value_pairs": {},
        "line_items": [],
        "tables": []
    }
    
    # Extract entities (key-value pairs) with confidence scores
    for entity in document.entities:
        entity_info = {
            "type": entity.type_,
            "mention_text": entity.mention_text,
            "confidence": round(entity.confidence, 4),
            "normalized_value": None
        }
        
        # Get normalized value if available
        if entity.normalized_value:
            if entity.normalized_value.text:
                entity_info["normalized_value"] = entity.normalized_value.text
            elif entity.normalized_value.date_value:
                date_val = entity.normalized_value.date_value
                entity_info["normalized_value"] = f"{date_val.year}-{date_val.month:02d}-{date_val.day:02d}"
            elif entity.normalized_value.money_value:
                money_val = entity.normalized_value.money_value
                entity_info["normalized_value"] = {
                    "amount": money_val.units + (money_val.nanos / 1e9),
                    "currency": money_val.currency_code
                }
        
        invoice_data["entities"].append(entity_info)
        
        # Also store in key_value_pairs for easy access
        invoice_data["key_value_pairs"][entity.type_] = {
            "value": entity.mention_text,
            "confidence": round(entity.confidence, 4),
            "normalized": entity_info["normalized_value"]
        }
        
        # Extract line items (nested entities)
        if entity.type_ == "line_item":
            line_item = {
                "confidence": round(entity.confidence, 4),
                "properties": {}
            }
            
            for prop in entity.properties:
                line_item["properties"][prop.type_] = {
                    "value": prop.mention_text,
                    "confidence": round(prop.confidence, 4)
                }
            
            invoice_data["line_items"].append(line_item)
    
    # Extract tables with confidence scores
    for page in document.pages:
        for table_idx, table in enumerate(page.tables):
            table_data = {
                "page": page.page_number,
                "table_index": table_idx,
                "rows": table.body_rows.__len__() if hasattr(table, 'body_rows') else 0,
                "columns": table.header_rows[0].cells.__len__() if table.header_rows else 0,
                "confidence": round(table.confidence, 4) if hasattr(table, 'confidence') else None,
                "headers": [],
                "data": []
            }
            
            # Extract header row
            if table.header_rows:
                for cell in table.header_rows[0].cells:
                    header_text = get_text_from_layout(cell.layout, document.text)
                    table_data["headers"].append({
                        "text": header_text,
                        "confidence": round(cell.layout.confidence, 4) if hasattr(cell.layout, 'confidence') else None
                    })
            
            # Extract data rows
            if hasattr(table, 'body_rows'):
                for row in table.body_rows:
                    row_data = []
                    for cell in row.cells:
                        cell_text = get_text_from_layout(cell.layout, document.text)
                        row_data.append({
                            "text": cell_text,
                            "confidence": round(cell.layout.confidence, 4) if hasattr(cell.layout, 'confidence') else None
                        })
                    table_data["data"].append(row_data)
            
            invoice_data["tables"].append(table_data)
    
    return invoice_data


def get_text_from_layout(layout, full_text):
    """Extract text from layout using text anchors"""
    if not layout.text_anchor:
        return ""
    
    text = ""
    for segment in layout.text_anchor.text_segments:
        start_index = int(segment.start_index) if segment.start_index else 0
        end_index = int(segment.end_index) if segment.end_index else len(full_text)
        text += full_text[start_index:end_index]
    
    return text.strip()


def process_invoice(file_path, output_file=None):
    """Process a single invoice and save results with confidence scores"""
    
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
        
        # Extract with confidence scores
        invoice_data = extract_invoice_with_confidence(file_path)
        
        # Determine output file
        if not output_file:
            output_file = os.path.splitext(filename)[0] + "_with_confidence.json"
        
        # Save results
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(invoice_data, f, indent=2, ensure_ascii=False)
        
        print(f"✓ Saved results to {output_file}")
        
        # Print summary
        print(f"\n=== Extraction Summary ===")
        print(f"Total entities extracted: {len(invoice_data['entities'])}")
        print(f"Line items found: {len(invoice_data['line_items'])}")
        print(f"Tables found: {len(invoice_data['tables'])}")
        
        print(f"\n=== Key-Value Pairs with Confidence ===")
        for key, data in invoice_data["key_value_pairs"].items():
            print(f"{key}: {data['value']} (confidence: {data['confidence']})")
        
        return invoice_data
        
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Example usage
    IMAGE_PATH = "Generated_invoices_PO_number/ex8/invoice_1.png"  # Update this path
    OUTPUT_FILE = "invoice_parsed_with_confidence.json"
    
    if os.path.exists(IMAGE_PATH):
        process_invoice(IMAGE_PATH, OUTPUT_FILE)
    else:
        print(f"Error: File not found: {IMAGE_PATH}")
        print("Please update IMAGE_PATH to point to your invoice image.")
