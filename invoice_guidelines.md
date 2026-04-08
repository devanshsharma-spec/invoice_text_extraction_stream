# Invoice Generation Guidelines

This document defines the rules and requirements for generating valid invoices for testing and validation purposes.

## Required Fields

Every invoice MUST include the following fields:

### Header Information
- **Invoice ID/Number**: Unique identifier for the invoice (e.g., "INV-2024-001", "2024-5678")
- **PO Number**: Purchase Order number (e.g., "PO-123456", "GS-789012")
- **Invoice Date**: Date the invoice was issued (format: MM/DD/YYYY or YYYY-MM-DD)
- **Due Date**: Payment due date (format: MM/DD/YYYY or YYYY-MM-DD)

### Supplier Information
- Company/Individual Name
- Street Address
- City, State, ZIP Code
- Email Address
- Phone Number (optional)
- Tax ID or VAT Number (optional)

### Customer Information
- Company/Individual Name
- Street Address
- City, State, ZIP Code
- Contact Person (optional)
- Email or Phone (optional)

### Line Items
Each line item MUST include:
- **Date**: Date of service or delivery
- **Description**: Clear description of the service or product
- **Quantity or Hours**: Amount of units or time spent
- **Rate or Unit Price**: Cost per unit or hourly rate
- **Amount**: Total for the line item (Quantity × Rate)

### Financial Summary
- **Subtotal**: Sum of all line items before tax
- **Tax**: Tax amount (if applicable)
- **Total**: Final amount due (Subtotal + Tax)
- **Currency**: Currency code (USD, GBP, EUR, etc.)

## Formatting Rules

### Dates
- Use consistent date format throughout the invoice
- Dates must be realistic (not in the far future or distant past)
- Due date should be after invoice date

### Monetary Values
- Include currency symbol ($ £ € etc.) or currency code
- Use proper decimal formatting (e.g., $1,234.56)
- All calculations must be mathematically correct
- Subtotal = Sum of all line item amounts
- Total = Subtotal + Tax

### Text and Layout
- All text must be clearly legible
- Use professional fonts (Arial, Helvetica, Times New Roman, etc.)
- Maintain consistent spacing and alignment
- No overlapping text or visual artifacts
- Clean, professional appearance

### Company Names and Addresses
- Use realistic company names (avoid generic names like "Company A")
- Use complete addresses with street, city, state, and ZIP
- Email addresses should follow standard format (name@domain.com)
- Phone numbers should follow standard format ((123) 456-7890 or +1-123-456-7890)

## Optional Fields

The following fields are optional but recommended:

- **Project Information**: Project name, number, or phase
- **Payment Terms**: Net 30, Due on Receipt, etc.
- **Notes**: Additional instructions or thank you message
- **Bank Details**: For wire transfers or ACH payments
- **Retainer Information**: If applicable
- **Additional Costs**: Travel, materials, etc.

## Line Item Variations

### Time-Based Billing
For professional services (legal, consulting, etc.):
- Date of service
- Person who performed the work (name or initials)
- Description of work performed
- Hours worked
- Hourly rate
- Total amount (Hours × Rate)

### Product-Based Billing
For goods or fixed-price services:
- Date of delivery or service
- Product or service description
- Quantity
- Unit price
- Total amount (Quantity × Unit Price)

### Mixed Billing
Invoices may include both time-based and product-based line items.

## Validation Rules

### Mathematical Accuracy
- Each line item amount = Quantity × Rate (or Hours × Rate)
- Subtotal = Sum of all line item amounts
- Total = Subtotal + Tax
- All numbers must be consistent and accurate

### Data Consistency
- Invoice date ≤ Due date
- All dates should be in the same format
- Currency should be consistent throughout
- Company information should be complete

### Completeness
- No required fields should be empty or missing
- At least one line item must be present
- Supplier and customer information must be complete
- Financial summary must be present

## Examples of Valid Invoices

### Professional Services Invoice
- Multiple line items with dates, descriptions, hours, rates
- Person/attorney initials for each entry
- Subtotal and total clearly shown
- Project or case reference included

### Product/Service Invoice
- Line items with product descriptions
- Quantities and unit prices
- Tax calculation shown
- Payment terms included

### Mixed Invoice
- Some line items are time-based (hours × rate)
- Some line items are product-based (quantity × unit price)
- Clear separation or labeling of different types
- Accurate totals for all sections

## Common Errors to Avoid

1. Missing PO Number field
2. Incorrect mathematical calculations
3. Inconsistent date formats
4. Missing required fields (invoice number, dates, amounts)
5. Overlapping or illegible text
6. Black lines or visual artifacts
7. Incomplete addresses
8. Missing currency indicators
9. Line items without amounts or descriptions
10. Subtotal not matching sum of line items
