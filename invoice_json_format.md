# Invoice JSON Format

This document defines the expected JSON structure for invoice data extraction.

## JSON Schema

```json
{
  "invoice_id": "string | null",
  "PO_number": "string | null",
  "invoice_date": "YYYY-MM-DD | null",
  "due_date": "YYYY-MM-DD | null",
  "supplier": {
    "name": "string | null",
    "address": "string | null",
    "city": "string | null",
    "state": "string | null",
    "zip": "string | null",
    "email": "string | null",
    "phone": "string | null",
    "fax": "string | null",
    "tax_id": "string | null"
  },
  "customer": {
    "name": "string | null",
    "address": "string | null",
    "city": "string | null",
    "state": "string | null",
    "zip": "string | null",
    "contact_person": "string | null",
    "email": "string | null",
    "phone": "string | null"
  },
  "project": {
    "name": "string | null",
    "number": "string | null",
    "phase": "string | null",
    "description": "string | null"
  },
  "amounts": {
    "subtotal": "number | null",
    "tax": "number | null",
    "total": "number | null",
    "currency": "string | null"
  },
  "line_items": [
    {
      "date": "YYYY-MM-DD | null",
      "person": "string | null",
      "abbreviation": "string | null",
      "description": "string | null",
      "hours": "number | null",
      "quantity": "number | null",
      "unit": "string | null",
      "rate": "number | null",
      "unit_price": "number | null",
      "amount": "number | null"
    }
  ],
  "additional_fields": {
    "key": "value"
  }
}
```

## Field Descriptions

### Top Level

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `invoice_id` | string | Yes | Unique invoice identifier or number |
| `PO_number` | string | Yes | Purchase Order number |
| `invoice_date` | string | Yes | Invoice issue date (format: YYYY-MM-DD) |
| `due_date` | string | No | Payment due date (format: YYYY-MM-DD) |
| `supplier` | object | Yes | Supplier/vendor information |
| `customer` | object | Yes | Customer/client information |
| `project` | object | No | Project or case details |
| `amounts` | object | Yes | Financial summary |
| `line_items` | array | Yes | List of invoice line items |
| `additional_fields` | object | No | Extra fields not in standard schema |

### Supplier Object

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | Yes | Supplier company or individual name |
| `address` | string | Yes | Street address |
| `city` | string | Yes | City |
| `state` | string | No | State or region |
| `zip` | string | Yes | Postal/ZIP code |
| `email` | string | No | Contact email |
| `phone` | string | No | Phone number |
| `fax` | string | No | Fax number |
| `tax_id` | string | No | Tax ID or VAT registration number |

### Customer Object

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | Yes | Customer company or individual name |
| `address` | string | Yes | Street address |
| `city` | string | No | City |
| `state` | string | No | State or region |
| `zip` | string | No | Postal/ZIP code |
| `contact_person` | string | No | Contact person name |
| `email` | string | No | Contact email |
| `phone` | string | No | Phone number |

### Project Object

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | No | Project or case name |
| `number` | string | No | Project or case reference number |
| `phase` | string | No | Project phase (e.g., "Phase 1", "IP Litigation") |
| `description` | string | No | Brief project description |

### Amounts Object

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `subtotal` | number | Yes | Sum of line items before tax |
| `tax` | number | No | Tax amount |
| `total` | number | Yes | Final total including tax |
| `currency` | string | No | Currency code (USD, GBP, EUR, etc.) |

### Line Items Array

Each line item object contains:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `date` | string | Yes | Date of service/delivery (YYYY-MM-DD) |
| `person` | string | No | Person who performed the work |
| `abbreviation` | string | No | Person's initials or abbreviation |
| `description` | string | Yes | Service or product description |
| `hours` | number | No | Hours worked (for time-based billing) |
| `quantity` | number | No | Quantity of items (for product billing) |
| `unit` | string | No | Unit of measurement (hours, items, etc.) |
| `rate` | number | No | Hourly or per-unit rate |
| `unit_price` | number | No | Fixed price per unit |
| `amount` | number | No | Total for this line item |

### Additional Fields Object

Free-form object for any extra data not covered by the standard schema. Common examples:

- `notes`: Payment terms or instructions
- `court`: Court name (legal invoices)
- `court_ref_no`: Court reference number
- `balance_due`: Remaining balance after payments
- `customer_notes`: Retainer or account details
- `total_costs_advanced`: Sum of disbursements

## Data Type Rules

### Strings
- Use `null` for missing values
- Trim whitespace
- Empty strings should be converted to `null`

### Numbers
- Always use numeric type (not strings)
- Remove currency symbols ($, £, €)
- Remove thousands separators (commas)
- Use decimal notation (e.g., 1234.56)
- Use `null` for missing values

### Dates
- Format: `YYYY-MM-DD`
- Use `null` for missing or unparseable dates
- Convert all date formats to ISO 8601

### Arrays
- `line_items` must always be an array (even if empty)
- Extract EVERY date entry as a separate line item
- Include entries even if they have no amount

### Objects
- `additional_fields` must always be present (use `{}` if empty)
- All nested objects must be present (use null values for missing fields)

## Validation Rules

### Required Fields
- `invoice_id` or `PO_number` (at least one must be present)
- `invoice_date`
- `supplier.name`
- `customer.name`
- At least one line item in `line_items`

### Mathematical Consistency
- Line item `amount` should equal `hours × rate` or `quantity × unit_price`
- `amounts.subtotal` should equal sum of all line item amounts
- `amounts.total` should equal `subtotal + tax`

### Date Consistency
- `due_date` should be >= `invoice_date`
- Line item dates should be <= `invoice_date`

## Complete Example

```json
{
  "invoice_id": "2024-5678",
  "PO_number": "GS-789012",
  "invoice_date": "2023-10-12",
  "due_date": "2023-11-11",
  "supplier": {
    "name": "Vertex Solutions Group",
    "address": "789 Innovation Way",
    "city": "San Francisco",
    "state": "CA",
    "zip": "94107",
    "email": "accounts.payable@vertexsolutions.io",
    "phone": null,
    "fax": null,
    "tax_id": null
  },
  "customer": {
    "name": "Global Tech Corp",
    "address": null,
    "city": null,
    "state": null,
    "zip": null,
    "contact_person": null,
    "email": null,
    "phone": null
  },
  "project": {
    "name": "Cloud Infrastructure Migration",
    "number": null,
    "phase": null,
    "description": null
  },
  "amounts": {
    "subtotal": 3162.5,
    "tax": null,
    "total": null,
    "currency": "USD"
  },
  "line_items": [
    {
      "date": "2023-10-01",
      "person": null,
      "abbreviation": null,
      "description": "Initial cloud environment assessment and strategic planning.",
      "hours": 1.5,
      "quantity": null,
      "unit": null,
      "rate": 175.0,
      "unit_price": null,
      "amount": 262.5
    },
    {
      "date": "2023-10-03",
      "person": null,
      "abbreviation": null,
      "description": "Network configuration and security group setup.",
      "hours": 4.2,
      "quantity": null,
      "unit": null,
      "rate": 175.0,
      "unit_price": null,
      "amount": 735.0
    },
    {
      "date": "2023-10-01",
      "person": null,
      "abbreviation": null,
      "description": "Enterprise Server License (1 unit)",
      "hours": null,
      "quantity": 1,
      "unit": null,
      "rate": null,
      "unit_price": 890.0,
      "amount": 890.0
    }
  ],
  "additional_fields": {
    "customer_notes": "Retainer Details: Current retainer balance: $6,000.00",
    "balance_due": 340.0,
    "payment_confirmed": true
  }
}
```

## Common Extraction Patterns

### Time-Based Billing (Legal, Consulting)
```json
{
  "date": "2023-10-15",
  "person": "John Doe",
  "abbreviation": "JD",
  "description": "Client consultation and case review",
  "hours": 2.5,
  "rate": 350.0,
  "amount": 875.0
}
```

### Product-Based Billing
```json
{
  "date": "2023-10-15",
  "description": "Software License - Enterprise Edition",
  "quantity": 5,
  "unit": "licenses",
  "unit_price": 299.0,
  "amount": 1495.0
}
```

### Activity Without Amount
```json
{
  "date": "2023-10-15",
  "description": "Email correspondence (3 emails)",
  "quantity": 3,
  "unit": "emails",
  "amount": null
}
```
