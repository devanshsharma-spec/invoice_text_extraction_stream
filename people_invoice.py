from google import genai
from PIL import Image
import dotenv
import os
import io
import time
import glob

dotenv.load_dotenv()

# Initialize the new client
client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

# Find all reference images in the folder
input_dir = "Example_Invoices"
reference_images_paths = glob.glob(os.path.join(input_dir, "*.*"))
reference_images_paths = [p for p in reference_images_paths if p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]

# Filter to only process ex6
target_files = ['ex1', 'ex2', 'ex3', 'ex4', 'ex6', 'ex7', 'ex8', 'ex9', 'ex10']
reference_images_paths = [p for p in reference_images_paths if any(target in os.path.basename(p).lower() for target in target_files)]

if not reference_images_paths:
    print(f"No valid images found in {input_dir} matching {target_files}")
    exit(1)

print(f"Found {len(reference_images_paths)} images to process: {[os.path.basename(p) for p in reference_images_paths]}")

# Define base output directory
base_output_dir = "People_invoices"
os.makedirs(base_output_dir, exist_ok=True)

# Generate 5 invoices for each example invoice
INVOICES_PER_EXAMPLE = 1

for ref_idx, ref_path in enumerate(reference_images_paths, 1):
    ref_image = Image.open(ref_path)
    ref_name = os.path.basename(ref_path)
    ref_name_no_ext = os.path.splitext(ref_name)[0]
    
    # Create folder for this reference image
    output_dir = os.path.join(base_output_dir, ref_name_no_ext)
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"\n=== Processing reference image {ref_idx}/{len(reference_images_paths)}: {ref_name} ===")
    
    for j in range(1, INVOICES_PER_EXAMPLE + 1):
        print(f"Generating invoice {j}/{INVOICES_PER_EXAMPLE} from {ref_name}...")
        try:
            # UPDATED PROMPT: Explicitly requesting a visible PO Number
            response = client.models.generate_content(
                model="gemini-3.1-flash-image-preview",
                contents=[
                    f"""Generate a professional, high-resolution invoice (variation {j}) based on the layout and visual style of the reference image.

Strict Requirements:
1. **Data Rows:** Instead of general services or products, use individual people's names (e.g., 'Eleanor Vance', 'Marcus Thorne') as the primary line items.
2. **Table Columns:** The main table MUST include columns for 'Hours', 'Hourly Rate' (or 'Rate'), and 'Total' for each person listed.
3. **Header Info:** Ensure a clearly visible 'PO Number' or 'Purchase Order #' field is included in the top header section.
4. **Variety:** Use unique, professional company names, addresses, and dates.
5. **Quality Control:** - Text must be sharp and legible.
    - The layout must be clean with no black lines, overlapping text, or visual artifacts.
    - Generate a single, full-page invoice (not a collage).
6. **Calculations:** Ensure the math for (Hours * Rate = Total) appears logically consistent in the text.""",
                    ref_image
                ]
            )

            # Handle the output
            for part in response.candidates[0].content.parts:
                if part.inline_data:
                    # Save the generated image
                    img = Image.open(io.BytesIO(part.inline_data.data))
                    filename = os.path.join(output_dir, f"invoice_{j}.png")
                    img.save(filename)
                    print(f"Image saved as {filename}")
            
            # Small delay to avoid aggressive rate-limiting
            time.sleep(2)
            
        except Exception as e:
            print(f"Error generating invoice from {ref_name} (attempt {j}): {e}")