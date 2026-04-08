# Invoice Extraction API Documentation

Base URL: `http://localhost:8002`

## Table of Contents
- [Standard Invoice Endpoints](#standard-invoice-endpoints)
- [LEDES Invoice Endpoints](#ledes-invoice-endpoints)
- [Google Drive Endpoints](#google-drive-endpoints)
- [Google Cloud Storage Endpoints](#google-cloud-storage-endpoints)

---

## Standard Invoice Endpoints

### 1. Extract Single Invoice
Extract structured data from a single invoice file (PDF, PNG, JPG, JPEG).

**Endpoint:** `POST /extract-invoice-single`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-invoice-single \
  -F "file=@/path/to/invoice.pdf"
```

**Response:**
```json
{
  "filename": "invoice.pdf",
  "invoice_id": "INV-2024-001",
  "invoice_date": "2024-01-15",
  "supplier": {
    "name": "Law Firm LLC",
    "address": "123 Main St"
  },
  "line_items": [...],
  "amounts": {
    "total": 5000.00
  }
}
```

---

### 2. Extract Batch Invoices
Extract multiple invoices at once.

**Endpoint:** `POST /extract-invoice-batch`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-invoice-batch \
  -F "files=@/path/to/invoice1.pdf" \
  -F "files=@/path/to/invoice2.pdf" \
  -F "files=@/path/to/invoice3.png"
```

**Response:**
```json
{
  "count": 3,
  "invoices": [
    {
      "filename": "invoice1.pdf",
      "invoice_id": "INV-001",
      ...
    }
  ],
  "errors": []
}
```

---

## LEDES Invoice Endpoints

LEDES invoices require both a PDF file and a .ledes file (pipe-delimited format).

### 1. Extract LEDES Invoice Batch
Upload multiple PDF + .ledes file pairs for batch processing.

**Endpoint:** `POST /extract-ledes-invoice-batch`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-ledes-invoice-batch \
  -F "files=@/path/to/invoice_1.pdf" \
  -F "files=@/path/to/invoice_1.ledes" \
  -F "files=@/path/to/invoice_2.pdf" \
  -F "files=@/path/to/invoice_2.ledes"
```

**Notes:**
- Files must be uploaded in pairs with matching base names
- Example: `invoice_1.pdf` + `invoice_1.ledes`
- The system automatically pairs files by base name

**Response:**
```json
{
  "count": 2,
  "invoices": [
    {
      "filename": "invoice_1",
      "invoice_id": "INV-2024-001",
      "invoice_date": "2024-01-15",
      "supplier": {
        "name": "Law Firm LLC"
      },
      "line_items": [
        {
          "date": "2024-01-10",
          "person": "John Smith",
          "timekeeper_id": "JS001",
          "timekeeper_classification": "Partner",
          "description": "Legal research",
          "hours": 5.5,
          "rate": 450,
          "amount": 2475,
          "task_code": "L100",
          "activity_code": "A101"
        }
      ],
      "amounts": {
        "total": 15000.00
      },
      "extraction_confidence": 1.0
    }
  ],
  "errors": []
}
```

---

## Google Drive Endpoints

### Standard Invoices

#### 1. List Invoices in Google Drive Folder
**Endpoint:** `POST /invoices-gdrive-list`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/invoices-gdrive-list \
  -H "Content-Type: application/json" \
  -d '{
    "folder_url": "https://drive.google.com/drive/folders/YOUR_FOLDER_ID",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key_id": "key-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com",
      "client_id": "123456789",
      "auth_uri": "https://accounts.google.com/o/oauth2/auth",
      "token_uri": "https://oauth2.googleapis.com/token"
    }
  }'
```

**Response:**
```json
{
  "count": 5,
  "invoices": [
    {
      "file_id": "1abc123...",
      "name": "invoice_1.pdf",
      "size": 245678
    }
  ]
}
```

---

#### 2. Extract Invoice from Google Drive
**Endpoint:** `POST /extract-invoice-gdrive`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "file_id": "1abc123def456...",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

---

### LEDES Invoices on Google Drive

#### 3. List LEDES Invoice Pairs in Google Drive
**Endpoint:** `POST /ledes-invoice-gdrive-list`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/ledes-invoice-gdrive-list \
  -H "Content-Type: application/json" \
  -d '{
    "folder_url": "https://drive.google.com/drive/folders/YOUR_FOLDER_ID",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

**Response:**
```json
{
  "count": 3,
  "invoice_pairs": [
    {
      "base_name": "invoice_1",
      "pdf": {
        "file_id": "1abc123...",
        "name": "invoice_1.pdf",
        "size": 245678
      },
      "ledes": {
        "file_id": "1def456...",
        "name": "invoice_1.ledes",
        "size": 12345
      }
    }
  ]
}
```

---

#### 4. Extract LEDES Invoice from Google Drive
**Endpoint:** `POST /extract-ledes-invoice-gdrive`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-ledes-invoice-gdrive \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_file_id": "1abc123def456...",
    "ledes_file_id": "1ghi789jkl012...",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

**Response:**
```json
{
  "pdf_file_id": "1abc123...",
  "ledes_file_id": "1ghi789...",
  "pdf_filename": "invoice_1.pdf",
  "ledes_filename": "invoice_1.ledes",
  "invoice_id": "INV-2024-001",
  "line_items": [...],
  "extraction_confidence": 1.0
}
```

---

## Google Cloud Storage Endpoints

### Standard Invoices

#### 1. List Invoices in GCS Bucket
**Endpoint:** `POST /invoice-gcs-list`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "your-bucket-name",
    "prefix": "invoices/2024/",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

**Response:**
```json
{
  "count": 10,
  "invoices": [
    {
      "blob_name": "invoices/2024/invoice_1.pdf",
      "size": 245678
    }
  ]
}
```

---

#### 2. Extract Invoice from GCS
**Endpoint:** `POST /extract-invoice-gcs`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "your-bucket-name",
    "file_path": "invoices/2024/invoice_1.pdf",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

---

### LEDES Invoices on GCS

#### 3. List LEDES Invoice Pairs in GCS Bucket
**Endpoint:** `POST /ledes-invoice-gcs-list`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/ledes-invoice-gcs-list \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "your-bucket-name",
    "prefix": "ledes-invoices/2024/",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

**Response:**
```json
{
  "count": 5,
  "invoice_pairs": [
    {
      "base_name": "invoice_1",
      "pdf": {
        "blob_name": "ledes-invoices/2024/invoice_1.pdf",
        "size": 245678
      },
      "ledes": {
        "blob_name": "ledes-invoices/2024/invoice_1.ledes",
        "size": 12345
      }
    }
  ]
}
```

---

#### 4. Extract LEDES Invoice from GCS
**Endpoint:** `POST /extract-ledes-invoice-gcs`

**cURL Example:**
```bash
curl -X POST http://localhost:8002/extract-ledes-invoice-gcs \
  -H "Content-Type: application/json" \
  -d '{
    "bucket": "your-bucket-name",
    "pdf_path": "ledes-invoices/2024/invoice_1.pdf",
    "ledes_path": "ledes-invoices/2024/invoice_1.ledes",
    "service_account_key": {
      "type": "service_account",
      "project_id": "your-project-id",
      "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "your-service-account@project.iam.gserviceaccount.com"
    }
  }'
```

**Response:**
```json
{
  "pdf_blob_name": "ledes-invoices/2024/invoice_1.pdf",
  "ledes_blob_name": "ledes-invoices/2024/invoice_1.ledes",
  "invoice_id": "INV-2024-001",
  "invoice_date": "2024-01-15",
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

## Health Check

**Endpoint:** `GET /health`

**cURL Example:**
```bash
curl http://localhost:8002/health
```

**Response:**
```json
{
  "status": "ok"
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

### Field Descriptions:
- **F** = Fee (billable time)
- **E** = Expense (disbursement)
- **I** = Invoice adjustment
- Dates are in YYYYMMDD format
- Amounts are decimal numbers
- All fields are pipe-delimited (|)

---

## Error Handling

All endpoints return appropriate HTTP status codes:
- `200` - Success
- `400` - Bad request (missing parameters, invalid format)
- `500` - Server error (processing failure)

Error responses include a `detail` field with the error message:
```json
{
  "detail": "Error message here"
}
```

---

## Running the API

Start the server:
```bash
python api.py
```

Or with uvicorn:
```bash
uvicorn api:app --host 0.0.0.0 --port 8002 --reload
```

The API will be available at `http://localhost:8002`

Interactive API documentation (Swagger UI): `http://localhost:8002/docs`
