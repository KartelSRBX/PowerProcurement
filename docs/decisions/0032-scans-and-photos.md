# 0032. Scans and photos of supplier answers

Status: accepted, not run against the live API yet

## Context

[ADR 0011](0011-supplier-files-and-order-letters.md) refused a PDF without a text layer. Small suppliers often send a photo or a scan of a stamped offer.

## Decisions

- **The model reads the picture; there is no separate OCR.** No extra program to install and keep up to date, and tables survive better than in
  plain OCR text. The price is that it works only with a key; without one the app says so and offers entry by hand.
- **Transcript first.** The answer starts with the text as seen, `[unreadable]` where it cannot be read, and only then the fields. The person compares
  the transcript with the paper, not only the numbers with a feeling.
- **Always a warning.** A misread digit looks like any other digit, so a high confidence does not remove the warning. As before, code adds up the
  totals and nothing is an offer until a person saves it.
- **Send little.** At most 10 pages; photos are turned upright, reduced to the size the model uses, and saved again without the camera's data.
- **Text wins.** A PDF with any text goes the old, cheaper way. Its picture pages are marked in the text, not read silently.

## Not decided here

- Reading both text and picture pages of one PDF; scanned contracts in the Legal tab.
