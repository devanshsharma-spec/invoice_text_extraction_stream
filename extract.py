import os
import json
import argparse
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
        
        # Extract structured data with confidence from Document AI
        invoice_data = extract_structured_with_docai(file_path)
        
        # Save structured JSON
        output_file = os.path.join(
            output_folder,
            os.path.splitext(filename)[0] + ".json"
        )
        
        with open(output_file, "w") as f:
            json.dump(invoice_data, f, indent=2)
        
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
                f.write(invoice_data.get("raw_text", ""))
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
            
            # Extract structured data with confidence from Document AI
            invoice_data = extract_structured_with_docai(path)
            
            # Save structured JSON
            output_file = os.path.join(
                output_folder,
                os.path.splitext(file)[0] + ".json"
            )
            
            with open(output_file, "w") as f:
                json.dump(invoice_data, f, indent=2)
            
            print(f"✓ Saved JSON to {output_file}")
            
            # Optionally save extracted text
            if text_output_folder:
                text_file = os.path.join(
                    text_output_folder,
                    os.path.splitext(file)[0] + ".txt"
                )
                with open(text_file, "w", encoding="utf-8") as f:
                    f.write(invoice_data.get("raw_text", ""))
                print(f"✓ Saved text to {text_file}")
            
            print()
            
        except Exception as e:
            print(f"✗ Error {file}: {str(e)}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract invoice data using Document AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process a single file
  python extract.py --file invoice.pdf --output ./results
  
  # Process a single file without saving text
  python extract.py --file invoice.pdf --output ./results --no-text
  
  # Process a folder
  python extract.py --folder ./invoices --output ./results
        """
    )
    
    parser.add_argument(
        "--file",
        type=str,
        help="Path to a single invoice file (PDF, PNG, JPG, JPEG)"
    )
    
    parser.add_argument(
        "--folder",
        type=str,
        help="Path to a folder containing invoice files"
    )
    
    parser.add_argument(
        "--output",
        type=str,
        required=True,
        help="Output folder path for extracted JSON files"
    )
    
    parser.add_argument(
        "--no-text",
        action="store_true",
        help="Don't save extracted text files (only save JSON)"
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.file and not args.folder:
        parser.error("Either --file or --folder must be specified")
    
    if args.file and args.folder:
        parser.error("Cannot specify both --file and --folder")
    
    print("Using Document AI for extraction only\n")
    
    # Process single file
    if args.file:
        if not os.path.exists(args.file):
            print(f"Error: File not found: {args.file}")
            exit(1)
        
        print(f"Input file: {args.file}")
        print(f"Output folder: {args.output}\n")
        
        process_single_file(args.file, args.output, save_text=not args.no_text)
        print(f"Done! Results saved to {args.output}/")
    
    # Process folder
    elif args.folder:
        if not os.path.exists(args.folder):
            print(f"Error: Folder not found: {args.folder}")
            exit(1)
        
        print(f"Input folder: {args.folder}")
        print(f"Output folder: {args.output}")
        
        text_output = None if args.no_text else os.path.join(args.output, "extracted_text")
        if text_output:
            print(f"Extracted Text: {text_output}")
        
        print()
        process_folder(args.folder, args.output, text_output)
        print(f"Done! Results saved to {args.output}/")