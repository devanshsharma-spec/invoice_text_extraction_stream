# Invoice JSON Output Schema

This document describes the structure of the JSON files produced by `extractor.py`. Each invoice image is processed by Google Document AI (text extraction) and then structured by OpenAI GPT-4o into the format below.

---

## Top-Level Fields

| Field | Type | Description |
|---|---|---|
| `invoice_id` | string \| null | The invoice number or identifier as printed on the document |
| `PO_number` | string \| null | Purchase Order number associated with the invoice |
| `invoice_date` | string \| null | Date the invoice was issued — format `YYYY-MM-DD` |
| `due_date` | string \| null | Payment due date — format `YYYY-MM-DD` |
| `supplier` | object | The party issuing the invoice |
| `customer` | object | The party being billed |
| `project` | object | Project or case context for the invoice |
| `amounts` | object | Summary financial figures |
| `line_items` | array | Individual service or product entries |
| `additional_fields` | object | Any extra fields that don't fit the standard schema |

---

## `supplier`

The company or individual sending the invoice.

| Field | Type | Description |
|---|---|---|
| `name` | string \| null | Supplier's business or individual name |
| `address` | string \| null | Street address |
| `city` | string \| null | City |
| `state` | string \| null | State or region |
| `zip` | string \| null | Postal / ZIP code |
| `email` | string \| null | Billing or contact email |
| `phone` | string \| null | Phone number |
| `fax` | string \| null | Fax number |
| `tax_id` | string \| null | Tax ID, VAT registration number, or equivalent |

---

## `customer`

The company or individual receiving the invoice.

| Field | Type | Description |
|---|---|---|
| `name` | string \| null | Customer's business or individual name |
| `address` | string \| null | Street address |
| `city` | string \| null | City |
| `state` | string \| null | State or region |
| `zip` | string \| null | Postal / ZIP code |
| `contact_person` | string \| null | Named contact at the customer (e.g. accounts payable manager) |
| `email` | string \| null | Customer contact email |
| `phone` | string \| null | Customer phone number |

---

## `project`

Contextual information about the engagement, case, or project the invoice relates to.

| Field | Type | Description |
|---|---|---|
| `name` | string \| null | Project or case name |
| `number` | string \| null | Project or case reference number |
| `phase` | string \| null | Phase of the project (e.g. `"IP Litigation"`, `"Phase 1"`) |
| `description` | string \| null | Short description of the work scope |

---

## `amounts`

High-level financial summary.

| Field | Type | Description |
|---|---|---|
| `subtotal` | number \| null | Sum of line items before tax |
| `tax` | number \| null | Tax amount (VAT, GST, sales tax, etc.) |
| `total` | number \| null | Final total due including tax |
| `currency` | string \| null | Currency code (e.g. `"USD"`, `"GBP"`) |

> All monetary values are plain numbers with currency symbols removed (e.g. `1365.0` not `"$1,365.00"`).

---

## `line_items`

An array of individual entries. Every date entry from the original invoice is extracted as a separate line item, even if it has no associated amount.

| Field | Type | Description |
|---|---|---|
| `date` | string \| null | Date of the activity or delivery — format `YYYY-MM-DD` |
| `person` | string \| null | Name or initials of the person who performed the work |
| `abbreviation` | string \| null | Short code as shown on the invoice (e.g. attorney initials `"CB"`, `"KR"`) |
| `description` | string \| null | Full description of the service, activity, or product |
| `hours` | number \| null | Time spent in hours (e.g. `2.5`) |
| `quantity` | number \| null | Unit count for product-based or countable items (e.g. number of emails, licenses) |
| `unit` | string \| null | Unit label for the quantity (e.g. `"hours"`, `"emails"`, `"calls"`, `"Months"`) |
| `rate` | number \| null | Hourly or per-unit billing rate |
| `unit_price` | number \| null | Fixed price per unit for product line items (used instead of `rate` when not time-based) |
| `amount` | number \| null | Total for this line item. `null` if not stated on the invoice |

### Line Item Notes

- `hours` + `rate` → time-based billing: `amount = hours × rate`
- `quantity` + `unit_price` → product/fixed-price billing: `amount = quantity × unit_price`
- `amount` can be `null` when the invoice lists an activity without a corresponding charge (e.g. advisory emails or phone calls billed as a group total elsewhere)
- `person` and `abbreviation` may overlap; `person` holds the full name when available, `abbreviation` holds the short code as printed on the invoice

---

## `additional_fields`

A free-form object for any invoice data that doesn't map to the standard fields above. Contents vary by invoice type. Common examples:

| Example Key | Type | Description |
|---|---|---|
| `notes` | string | Payment terms, thank-you messages, or general instructions |
| `court` | string | Court name for legal invoices |
| `court_ref_no` | string | Court reference number |
| `funding_type` | string | Funding arrangement (e.g. `"Public/LAA"`) |
| `counsel` | string | Named counsel on legal invoices |
| `balance_due` | number | Remaining balance after retainer or partial payment applied |
| `customer_notes` | string | Retainer details or account balance notes |
| `total_costs_advanced` | number | Sum of disbursements or costs advanced |
| `received_by` | string | Initials of person who received/stamped the invoice |
| `received_date` | string | Date the invoice was received internally |
| `payment_confirmed` | boolean | Indicates payment has been confirmed |

If no extra fields are found, this object is empty: `{}`.

---

## Full Example

```json
{
  "invoice_id": "AP-9911",
  "PO_number": "PO-8002012",
  "invoice_date": "2023-11-15",
  "due_date": "2023-12-15",
  "supplier": {
    "name": "ARCHITECTURAL PARTNERS LLP",
    "address": "512 E. Wilson St., Suite 410",
    "city": "Madison",
    "state": "WI",
    "zip": "53703",
    "email": "contact@archpartnersllp.com",
    "phone": "608-555-0123",
    "fax": null,
    "tax_id": null
  },
  "customer": {
    "name": "CITY OF PORTLAND",
    "address": "222 NW 5th Avenue",
    "city": "Portland",
    "state": "OR",
    "zip": "97209",
    "contact_person": "Project Manager",
    "email": null,
    "phone": null
  },
  "project": {
    "name": "Lakeview Center Expansion",
    "number": "LCX-22001",
    "phase": null,
    "description": "Project Services - Lakeview Center Expansion"
  },
  "amounts": {
    "subtotal": null,
    "tax": null,
    "total": null,
    "currency": null
  },
  "line_items": [
    {
      "date": "2023-10-09",
      "person": "JD",
      "abbreviation": null,
      "description": "Revision of Scheme A based on PDC feedback",
      "hours": 2.1,
      "quantity": null,
      "unit": null,
      "rate": 180.0,
      "unit_price": null,
      "amount": 378.0
    },
    {
      "date": "2023-10-28",
      "person": null,
      "abbreviation": null,
      "description": "Landscape Design integration and tree survey",
      "hours": null,
      "quantity": null,
      "unit": null,
      "rate": null,
      "unit_price": null,
      "amount": null
    }
  ],
  "additional_fields": {}
}
```

---

## Null Value Conventions

- All fields default to `null` when the information is not present on the invoice
- Monetary values are always plain numbers — no currency symbols or commas
- Dates are always `YYYY-MM-DD` strings, or `null` if unparseable
- `additional_fields` is always present but may be an empty object `{}`
