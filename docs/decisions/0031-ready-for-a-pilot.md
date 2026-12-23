# 0031. What a company needs before it can use this

Status: accepted

## Context

PP1.3 was a demo: letters went to a demo inbox, the quote was text, the panel was English, sign-in was off and the database started with
invented suppliers.

## Decisions

- **Real sending stays environment-only and narrow.** It needs the flag, a server with `starttls` or `ssl`, and an allow-list. A letter is marked
  `sending` before it goes; if the app stops in between, it is shown to a person and not repeated. Sending twice is worse than asking.
- **The PDF is drawn by code from the approved quote.** The model never sees or writes the document. VAT appears only when the company says it
  charges VAT; otherwise the PDF says that it does not.
- **The key of a translation is the English text itself.** No invented names to keep in step, the English panel works without a dictionary, and a check in
  `npm run lint` lists what has no Serbian text. Server messages are matched by pattern in the panel, so the API stays in English.
- **The AI limit counts, it does not block.** Stopping a buyer in the middle of a request costs more than a few documents.
- **One installation per company.** There is no separation of companies inside one database. The second compose file changes only what must
  differ from the demo, and CI starts it on every push.

## Not decided here

- Several companies in one installation, billing, a connection to SEF.
- Rasterised or signed PDFs; the quote is an offer, not a fiscal document.
