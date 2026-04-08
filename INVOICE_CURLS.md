# Invoices API Curl Reference

**Base URL:** `http://192.46.214.225:8002`

---

## Health Check

Verify the server is running:

```bash
curl http://192.46.214.225:8002/health
```

**Expected response:**
```json
{"status": "ok"}
```

---

## Extract Invoice

Upload an invoice file (PDF, PNG, JPG, JPEG) and receive structured JSON data.

**Endpoint:** `POST /extract-invoice-single`

### PDF

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-single \
  -F "file=@/path/to/invoice.pdf"
```

### PNG / JPG / JPEG

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-single \
  -F "file=@/path/to/invoice.png"
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-single \
  -F "file=@/path/to/invoice.pdf" \
  -o output.json
```

### Pretty-print the response

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-single \
  -F "file=@/path/to/invoice.pdf" | python3 -m json.tool
```

**Expected response:**
```json
{
  "filename": "invoice.pdf",
  "invoice_id": "INV-001",
  "invoice_date": "2024-01-15",
  "due_date": "2024-02-15",
  "supplier": { "name": "...", "address": "...", "email": "..." },
  "customer": { "name": "...", "address": "..." },
  "amounts": { "subtotal": 1000.00, "tax": 200.00, "total": 1200.00, "currency": "GBP" },
  "line_items": [
    { "date": "2024-01-10", "description": "...", "hours": 2, "rate": 200, "amount": 400 }
  ],
  "additional_fields": {}
}
```

---

## Batch Extract (Multiple Files Upload)

Upload multiple invoice files in one request. Failed files are reported in `errors` without blocking the rest.

**Endpoint:** `POST /extract-invoice-batch`

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-batch \
  -F "files=@/path/to/invoice_1.pdf" \
  -F "files=@/path/to/invoice_2.pdf" \
  -F "files=@/path/to/invoice_3.png"
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-batch \
  -F "files=@/path/to/invoice_1.pdf" \
  -F "files=@/path/to/invoice_2.pdf" \
  -o batch_results.json
```

**Response:**
```json
{
  "count": 2,
  "invoices": [
    {
      "filename": "invoice_1.pdf",
      "invoice_id": "INV-001",
      "invoice_date": "2024-01-15",
      "supplier": { "name": "..." },
      "customer": { "name": "..." },
      "amounts": { "total": 1200.00, "currency": "GBP" },
      "line_items": [ { "description": "...", "amount": 400 } ],
      "additional_fields": {}
    }
  ],
  "errors": [
    { "filename": "invoice_3.png", "error": "..." }
  ]
}
```

---

## Interactive API Docs

Open in a browser or fetch with curl:

```bash
curl http://192.46.214.225:8002/docs
```

---

## Google Drive — List Invoices

List all invoices in a Google Drive folder using user-provided credentials.

**Endpoint:** `POST /invoices-gdrive-list`

**Request Body:**
- `folder_url`: The Google Drive folder URL (e.g., `https://drive.google.com/drive/folders/1RvFv7T5WyVw0S6n8TxClszw8aJT8p1F4?usp=drive_link`)
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/invoices-gdrive-list \
  -H "Content-Type: application/json" \
  -d '{
    "folder_url": "https://drive.google.com/drive/folders/1RvFv7T5WyVw0S6n8TxClszw8aJT8p1F4?usp=drive_link",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

**Response:**
```json
{
  "count": 5,
  "invoices": [
    { "file_id": "1abc...", "name": "invoice_1.pdf", "size": 204800 },
    { "file_id": "1def...", "name": "invoice_2.pdf", "size": 153600 }
  ]
}
```

---

## Google Drive — Extract Invoice

Extract a single invoice from Google Drive using user-provided credentials.

> **Note:** Users must provide their own service account key with access to their Drive files.

**Endpoint:** `POST /extract-invoice-gdrive`

**Request Body:**
- `file_id`: The Google Drive file ID
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "file_id": "1abc...",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "file_id": "1abc...",
    "service_account_key": { ... }
  }' \
  -o gdrive_result.json
```

**Response:**
```json
{
  "file_id": "1abc...",
  "filename": "invoice_1.pdf",
  "invoice_id": "INV-001",
  "invoice_date": "2024-01-15",
  "supplier": { "name": "..." },
  "customer": { "name": "..." },
  "amounts": { "total": 1200.00, "currency": "GBP" },
  "line_items": [ { "description": "...", "amount": 400 } ],
  "additional_fields": {}
}
```

---

## Google Cloud Storage — List Invoices

List all invoices in a user's GCS bucket under a specified folder prefix.

**Endpoint:** `POST /invoice-gcs-list`

**Request Body:**
- `bucket`: Your GCS bucket name
- `prefix`: Folder path prefix (e.g., "Invoices/" or "folder/path/")
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "prefix": "folder/path/", #path to your invoices folder
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

**Response:**
```json
{
  "count": 5,
  "invoices": [
    { "blob_name": "folder/path/invoice_1.pdf", "size": 204800 },
    { "blob_name": "folder/path/invoice_2.pdf", "size": 153600 }
  ]
}
```

---

## Google Cloud Storage — Extract Invoice

Extract a single invoice from GCS using user-provided credentials.

**Endpoint:** `POST /extract-invoice-gcs`

**Request Body:**
- `bucket`: Your GCS bucket name
- `file_path`: Full path to the file in the bucket (e.g., "Invoices/invoice_1.pdf")
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "file_path": "folder/path/invoice_1.pdf",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "file_path": "folder/path/invoice_1.pdf",
    "service_account_key": { ... }
  }' \
  -o gcs_result.json
```

**Response:**
```json
{
  "blob_name": "folder/path/invoice_1.pdf",
  "invoice_id": "INV-001",
  "invoice_date": "2024-01-15",
  "supplier": { "name": "..." },
  "customer": { "name": "..." },
  "amounts": { "total": 1200.00, "currency": "GBP" },
  "line_items": [ { "description": "...", "amount": 400 } ],
  "additional_fields": {}
}
```

---

# LEDES Invoice Endpoints

LEDES invoices require both a PDF file and a .ledes file (pipe-delimited LEDES 1998B format with 24 fields).

---

## LEDES Batch Extract (Multiple File Pairs Upload)

Upload multiple PDF + .ledes file pairs in one request. Files are automatically paired by matching base names.

**Endpoint:** `POST /extract-ledes-invoice-batch`

**Requirements:**
- Files must be uploaded in pairs with matching base names
- Example: `invoice_1.pdf` + `invoice_1.ledes`
- The system automatically pairs files by base name

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-batch \
  -F "files=@/path/to/invoice_1.pdf" \
  -F "files=@/path/to/invoice_1.ledes" \
  -F "files=@/path/to/invoice_2.pdf" \
  -F "files=@/path/to/invoice_2.ledes"
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-batch \
  -F "files=@/path/to/invoice_1.pdf" \
  -F "files=@/path/to/invoice_1.ledes" \
  -F "files=@/path/to/invoice_2.pdf" \
  -F "files=@/path/to/invoice_2.ledes" \
  -o ledes_batch_results.json
```

**Response:**
```json
{
  "count": 2,
  "invoices": [
    {
      "filename": "invoice_1",
      "invoice_id": "INV-2024-001",
      "invoice_date": "2024-01-15",
      "supplier": { "name": "Law Firm LLC", "address": "..." },
      "customer": { "name": "Client Corp", "address": "..." },
      "amounts": { "total": 15000.00, "currency": "USD" },
      "line_items": [
        {
          "date": "2024-01-10",
          "person": "John Smith",
          "timekeeper_id": "JS001",
          "timekeeper_classification": "Partner",
          "description": "Legal research on contract law",
          "hours": 5.5,
          "rate": 450,
          "amount": 2475,
          "task_code": "L100",
          "expense_code": null,
          "activity_code": "A101",
          "exp_fee_type": "F",
          "adjustment_amount": 0,
          "fact_ids": ["FACT_TIMEKEEPER_ROLE", "FACT_TIMEKEEPER_HOURLY_RATE", "FACT_TIME_ENTRY_HOURS_PER_DAY"],
          "facts": {
            "FACT_TIMEKEEPER_ROLE": "Partner",
            "FACT_TIMEKEEPER_HOURLY_RATE": 450,
            "FACT_TIME_ENTRY_HOURS_PER_DAY": 5.5
          }
        }
      ],
      "extraction_confidence": 1.0
    }
  ],
  "errors": []
}
```

---

## Google Drive — List LEDES Files and Folders (Single Level)

List all files and folders in a Google Drive folder at a single level. Navigate into subfolders by calling this endpoint again with the subfolder URL.

**Endpoint:** `POST /ledes-invoice-gdrive-list`

**Request Body:**
- `folder_url`: The Google Drive folder URL
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/ledes-invoice-gdrive-list \
  -H "Content-Type: application/json" \
  -d '{
    "folder_url": "https://drive.google.com/drive/folders/1RvFv7T5WyVw0S6n8TxClszw8aJT8p1F4?usp=drive_link",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

**Response:**
```json
{
  "folder_id": "1RvFv7T5WyVw0S6n8TxClszw8aJT8p1F4",
  "folders_count": 2,
  "files_count": 4,
  "folders": [
    {
      "folder_id": "1xyz789...",
      "name": "2024_invoices",
      "type": "folder",
      "folder_url": "https://drive.google.com/drive/folders/1xyz789..."
    },
    {
      "folder_id": "1abc456...",
      "name": "archived",
      "type": "folder",
      "folder_url": "https://drive.google.com/drive/folders/1abc456..."
    }
  ],
  "files": [
    {
      "file_id": "1def123...",
      "name": "invoice_1.pdf",
      "size": 245678,
      "type": "file"
    },
    {
      "file_id": "1ghi456...",
      "name": "invoice_1.ledes",
      "size": 12345,
      "type": "file"
    }
  ]
}
```

**Navigation Example:**
To navigate into a subfolder, use the `folder_url` from the response:
```bash
curl -X POST http://192.46.214.225:8002/ledes-invoice-gdrive-list \
  -H "Content-Type: application/json" \
  -d '{
    "folder_url": "https://drive.google.com/drive/folders/1xyz789...",
    "service_account_key": { ... }
  }'
```

---

## Google Drive — Extract LEDES Invoice

Extract a single LEDES invoice from Google Drive using user-provided credentials.

**Endpoint:** `POST /extract-ledes-invoice-gdrive`

**Request Body:**
- `pdf_file_id`: The Google Drive file ID for the PDF
- `ledes_file_id`: The Google Drive file ID for the .ledes file
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_file_id": "1abc123def456...",
    "ledes_file_id": "1ghi789jkl012...",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_file_id": "1abc123...",
    "ledes_file_id": "1ghi789...",
    "service_account_key": { ... }
  }' \
  -o ledes_gdrive_result.json
```

**Response:**
```json
{
  "pdf_file_id": "1abc123...",
  "ledes_file_id": "1ghi789...",
  "pdf_filename": "invoice_1.pdf",
  "ledes_filename": "invoice_1.ledes",
  "invoice_id": "INV-2024-001",
  "invoice_date": "2024-01-15",
  "supplier": { "name": "Law Firm LLC" },
  "customer": { "name": "Client Corp" },
  "amounts": { "total": 15000.00, "currency": "USD" },
  "line_items": [
    {
      "date": "2024-01-10",
      "person": "Jane Doe",
      "timekeeper_id": "JD001",
      "hours": 8.5,
      "rate": 500,
      "amount": 4250
    }
  ],
  "extraction_confidence": 1.0
}
```

---

## Google Cloud Storage — List LEDES Files and Folders (Single Level)

List all files and folders in a GCS bucket at a single level. Navigate into subfolders by calling this endpoint again with the subfolder prefix.

**Endpoint:** `POST /ledes-invoice-gcs-list`

**Request Body:**
- `bucket`: Your GCS bucket name
- `prefix`: Folder path prefix (e.g., "" for root, "ledes-invoices/" for subfolder)
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/ledes-invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "prefix": "",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

**Response:**
```json
{
  "bucket": "YOUR_BUCKET_NAME",
  "current_prefix": "",
  "folders_count": 2,
  "files_count": 3,
  "folders": [
    {
      "prefix": "ledes-invoices/",
      "name": "ledes-invoices",
      "type": "folder"
    },
    {
      "prefix": "archived/",
      "name": "archived",
      "type": "folder"
    }
  ],
  "files": [
    {
      "blob_name": "invoice_1.pdf",
      "name": "invoice_1.pdf",
      "size": 245678,
      "type": "file"
    },
    {
      "blob_name": "invoice_1.ledes",
      "name": "invoice_1.ledes",
      "size": 12345,
      "type": "file"
    }
  ]
}
```

**Navigation Example:**
To navigate into a subfolder, use the `prefix` from the response:
```bash
curl -X POST http://192.46.214.225:8002/ledes-invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "prefix": "ledes-invoices/",
    "service_account_key": { ... }
  }'
```

**List root level:**
```bash
# Empty prefix or omit prefix field to list root level
curl -X POST http://192.46.214.225:8002/ledes-invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "prefix": "",
    "service_account_key": { ... }
  }'
```

---

## Google Cloud Storage — Extract LEDES Invoice

Extract a single LEDES invoice from GCS using user-provided credentials.

**Endpoint:** `POST /extract-ledes-invoice-gcs`

**Request Body:**
- `bucket`: Your GCS bucket name
- `pdf_path`: Full path to the PDF file in the bucket
- `ledes_path`: Full path to the .ledes file in the bucket
- `service_account_key`: Your service account JSON key as an object

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "pdf_path": "ledes-invoices/2024/invoice_1.pdf",
    "ledes_path": "ledes-invoices/2024/invoice_1.ledes",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "...",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@your-project.iam.gserviceaccount.com",
      "client_id": "...",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token",
      "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
      "client_x509_cert_url": "..."
    }
  }'
```

### Save response to a file

```bash
curl -X POST http://192.46.214.225:8002/extract-ledes-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "YOUR_BUCKET_NAME",
    "pdf_path": "ledes-invoices/2024/invoice_1.pdf",
    "ledes_path": "ledes-invoices/2024/invoice_1.ledes",
    "service_account_key": { ... }
  }' \
  -o ledes_gcs_result.json
```

**Response:**
```json
{
  "pdf_blob_name": "ledes-invoices/2024/invoice_1.pdf",
  "ledes_blob_name": "ledes-invoices/2024/invoice_1.ledes",
  "invoice_id": "INV-2024-001",
  "invoice_date": "2024-01-15",
  "supplier": { "name": "Law Firm LLC" },
  "customer": { "name": "Client Corp" },
  "amounts": { "total": 15000.00, "currency": "USD" },
  "line_items": [
    {
      "date": "2024-01-10",
      "person": "Jane Doe",
      "timekeeper_id": "JD001",
      "timekeeper_classification": "Partner",
      "description": "Legal research and analysis",
      "hours": 8.5,
      "rate": 500,
      "amount": 4250,
      "task_code": "L100",
      "activity_code": "A101"
    }
  ],
  "extraction_confidence": 1.0
}
```

---

## LEDES Format Notes

### LEDES 1998B Format
The system expects LEDES files in the 1998B format with 24 pipe-delimited fields:

```
INVOICE_DATE|INVOICE_NUMBER|CLIENT_ID|LAW_FIRM_MATTER_ID|INVOICE_TOTAL|BILLING_START_DATE|BILLING_END_DATE|INVOICE_DESCRIPTION|LINE_ITEM_NUMBER|EXP/FEE/INV_ADJ_TYPE|LINE_ITEM_NUMBER_OF_UNITS|LINE_ITEM_ADJUSTMENT_AMOUNT|LINE_ITEM_TOTAL|LINE_ITEM_DATE|LINE_ITEM_TASK_CODE|LINE_ITEM_EXPENSE_CODE|LINE_ITEM_ACTIVITY_CODE|TIMEKEEPER_ID|LINE_ITEM_DESCRIPTION|LAW_FIRM_ID|LINE_ITEM_UNIT_COST|TIMEKEEPER_NAME|TIMEKEEPER_CLASSIFICATION|CLIENT_MATTER_ID
```

### Example LEDES Line:
```
20240115|INV-001|CLIENT123|MATTER456|15000.00|20240101|20240115|Legal Services|1|F|8.5|0.00|4250.00|20240110|L100|E200|A101|JD001|Legal research and analysis|FIRM001|500.00|Jane Doe|Partner|CM-789
```

### Field Type Codes:
- **F** = Fee (billable time)
- **E** = Expense (disbursement)
- **I** = Invoice adjustment

### Date Format:
- LEDES dates are in YYYYMMDD format (e.g., "20240716")
- API converts these to YYYY-MM-DD format (e.g., "2024-07-16")

