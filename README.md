# Invoice Extractor

A Python tool that extracts structured data from invoice PDFs and images using Google Vision OCR and OpenAI's GPT-4.

## How It Works

1. **Input**: Reads invoice files (PDF, PNG, JPG, JPEG)
2. **Text Extraction**:
   - For PDFs with text layer → extracts text directly
   - For scanned PDFs or images → uses OCR (Google Vision API)
3. **Structuring**: Sends extracted text to OpenAI GPT-4 to convert into structured JSON
4. **Output**: Saves JSON files with invoice data

## Project Structure

```
.
├── invoice_extractor.py          # Main script
├── Example_Invoices/             # Sample invoice images
├── 100_generated_invoices/       # Batch of PDF invoices
├── results/                      # Extracted data from examples
├── results_generated/            # Extracted data from batch
└── venv/                         # Python virtual environment
```
## Setup

### 1. Install Python dependencies:
```bash
pip install -r requirements.txt
```

### 2. Set up Google Cloud Vision API:

a. Create a Google Cloud project at [Google Cloud Console](https://console.cloud.google.com/)

b. Enable the Vision API:
   - Go to "APIs & Services" > "Library"
   - Search for "Cloud Vision API"
   - Click "Enable"

c. Create a service account and download credentials:
   - Go to "APIs & Services" > "Credentials"
   - Click "Create Credentials" > "Service Account"
   - Fill in the details and create
   - Click on the service account, go to "Keys" tab
   - Click "Add Key" > "Create new key" > "JSON"
   - Download the JSON key file

d. Set the environment variable in your `.env` file:
```
GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/service-account-key.json"
```

### 3. Set up OpenAI API:

Create a `.env` file with your OpenAI API key:
```
OPENAI_API_KEY=your_key_here
```

## Usage

Run the script to process all invoices in the input folder:

```bash
python invoice_extractor.py
```

The script reads configuration from `config.json` to determine input/output folders and supported formats.

## Output Format

Each invoice is converted to JSON with fields like:
- Vendor information
- Bill-to details
- Invoice number and dates
- Line items (services/products)
- Amounts and totals
- Payment details

See `results/` folder for examples.
