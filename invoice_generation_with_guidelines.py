from google import genai
from PIL import Image
import dotenv
import os
import io
import time
import glob
import fitz  # PyMuPDF

dotenv.load_dotenv()

# Initialize the new client
client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

# Function to extract text from a guideline document
def extract_guideline_text(guideline_path):
    """Extract text from PDF, MD, or TXT guideline document"""
    file_ext = os.path.splitext(guideline_path)[1].lower()
    
    if file_ext == '.pdf':
        print(f"  Extracting text from PDF: {os.path.basename(guideline_path)}")
        guidelines = ""
        try:
            doc = fitz.open(guideline_path)
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()
                guidelines += text + "\n"
            doc.close()
            return guidelines
        except Exception as e:
            print(f"  Error reading PDF: {e}")
            return None
    elif file_ext in ['.md', '.txt']:
        with open(guideline_path, "r", encoding="utf-8") as f:
            return f.read()
    else:
        print(f"  Error: Unsupported file format '{file_ext}'. Use .pdf, .md, or .txt")
        return None

# Find all guideline documents in the Guideline_doc folder
GUIDELINE_DIR = "Guideline_doc"
if not os.path.exists(GUIDELINE_DIR):
    print(f"Error: Guideline directory not found at {GUIDELINE_DIR}")
    exit(1)

guideline_files = glob.glob(os.path.join(GUIDELINE_DIR, "*.*"))
guideline_files = [f for f in guideline_files if f.lower().endswith(('.pdf', '.md', '.txt'))]

if not guideline_files:
    print(f"No guideline documents found in {GUIDELINE_DIR}")
    exit(1)

print(f"Found {len(guideline_files)} guideline documents:")
for gf in guideline_files:
    print(f"  - {os.path.basename(gf)}")
print()

# Find all reference images in the folder
input_dir = "Example_Invoices"
reference_images_paths = glob.glob(os.path.join(input_dir, "*.*"))
reference_images_paths = [p for p in reference_images_paths if p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]

# Filter to process specific examples (modify as needed)
target_files = ['ex1', 'ex2', 'ex3', 'ex4', 'ex6', 'ex7', 'ex8', 'ex9', 'ex10']  # Add or remove as needed
reference_images_paths = [p for p in reference_images_paths if any(target in os.path.basename(p).lower() for target in target_files)]

if not reference_images_paths:
    print(f"No valid images found in {input_dir} matching {target_files}")
    exit(1)

print(f"Found {len(reference_images_paths)} reference images to process")
print()

# Define base output directory
base_output_dir = "Generated_with_guidelines"
os.makedirs(base_output_dir, exist_ok=True)

# Generate invoices for each example
INVOICES_PER_EXAMPLE = 1

# Process each guideline document
for guideline_idx, guideline_path in enumerate(guideline_files, 1):
    guideline_name = os.path.splitext(os.path.basename(guideline_path))[0]
    
    print(f"\n{'='*80}")
    print(f"PROCESSING GUIDELINE {guideline_idx}/{len(guideline_files)}: {guideline_name}")
    print(f"{'='*80}")
    
    # Extract guidelines text
    guidelines = extract_guideline_text(guideline_path)
    if guidelines is None:
        print(f"Skipping {guideline_name} due to extraction error")
        continue
    
    print(f"✓ Loaded guidelines (length: {len(guidelines)} characters)")
    
    # Create folder for this guideline type
    guideline_output_dir = os.path.join(base_output_dir, guideline_name)
    os.makedirs(guideline_output_dir, exist_ok=True)
    
    # Process each reference image with this guideline
    for ref_idx, ref_path in enumerate(reference_images_paths, 1):
        ref_image = Image.open(ref_path)
        ref_name = os.path.basename(ref_path)
        ref_name_no_ext = os.path.splitext(ref_name)[0]
        
        # Create folder for this reference image under the guideline folder
        output_dir = os.path.join(guideline_output_dir, ref_name_no_ext)
        os.makedirs(output_dir, exist_ok=True)
        
        print(f"\n  Processing reference image {ref_idx}/{len(reference_images_paths)}: {ref_name}")
        
        for j in range(1, INVOICES_PER_EXAMPLE + 1):
            print(f"    Generating invoice {j}/{INVOICES_PER_EXAMPLE}...", end=" ")
            try:
                # Construct prompt with guidelines
                prompt = f"""Use this image as a reference for layout and style.
Generate a new, unique, and professional invoice (variation {j}).

IMPORTANT: Follow these invoice generation guidelines strictly:

{guidelines}

Additional Requirements:
1. Use different company names, addresses, and realistic data.
2. Ensure all text is legible and the layout is clean.
3. Generate exactly one invoice, not a collage.
4. Do NOT include any black lines, overlapping text, or visual artifacts.
5. Generate a clean, professional, high-resolution invoice.
6. All calculations and totals must be mathematically correct.
7. Dates should be realistic and properly formatted.
8. Include all required fields as specified in the guidelines above."""

                response = client.models.generate_content(
                    model="gemini-3.1-flash-image-preview",
                    contents=[prompt, ref_image]
                )

                # Handle the output
                for part in response.candidates[0].content.parts:
                    if part.inline_data:
                        # Save the generated image
                        img = Image.open(io.BytesIO(part.inline_data.data))
                        filename = os.path.join(output_dir, f"invoice_{j}.png")
                        img.save(filename)
                        print(f"✓ Saved as {filename}")
                
                # Small delay to avoid rate-limiting
                time.sleep(2)
                
            except Exception as e:
                print(f"✗ Error: {e}")

print(f"\n{'='*80}")
print(f"=== GENERATION COMPLETE ===")
print(f"All invoices saved to {base_output_dir}/")
print(f"  - {len(guideline_files)} guideline types")
print(f"  - {len(reference_images_paths)} reference images per guideline")
print(f"  - {INVOICES_PER_EXAMPLE} invoices per reference image")
print(f"  - Total: {len(guideline_files) * len(reference_images_paths) * INVOICES_PER_EXAMPLE} invoices generated")
print(f"{'='*80}")
