# 0034. The order to a supplier as a document

Status: accepted

## Context

An order went out as a letter with quantities and one total. The supplier had no unit prices, delivery terms or company details to
invoice from, and the buyer's import software had nothing to read.

## Decisions

- **A PDF and an Excel file with the same content**, attached to the order letter and kept as sent (`order_files`). They are made by code
  from the saved offer; the AI does not touch them. The layout is shared with the customer quote (`backend/app/pdf_layout.py`).
- **What the offer does not say is left out.** No Incoterms rule, payment term or item price is filled in. When the item prices do not add
  up to the offer's total, the difference stands on its own line; it is not spread over the items. VAT is not mentioned: whether the supplier's price
  contains it is for the supplier's invoice.
- **The tariff code only from a saved calculation** of that offer, where a person entered it. The country in the file is the supplier's; the
  origin of the goods is not known at this point and is not claimed.
- **The Excel file is the way into PowerImport**, instead of an API between two installations. Label and value side by side, then one table with
  one heading row and real numbers. PowerImport reads it as an order without AI.
- **No company details, no document.** As with the quote, the letter then goes alone, and the page says so before the approval.
- **An order number of its own**, `PO-00012-4` (request and order), because a request can get a second order after a cancelled one. The request number
  stays in the subject: replies are matched by it.

## Not decided here

- Changing an order after it was sent, a delivery address other than the company's address, partial deliveries.
