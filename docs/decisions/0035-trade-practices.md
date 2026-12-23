# 0035. The Serbian law on trade practices

Status: accepted

## Context

From 1 January 2027 a buyer needs a written contract with every supplier of food, agricultural products, household chemicals, paper goods,
cosmetics and diapers by 31 March of the year (Zakon o trgovačkim praksama za određene vrste proizvoda, Sl. glasnik RS 35/2026, articles 3, 56
and 61). The contract check had no limit for the buyer's own payment term, and told a buyer of fresh food to ask for up to 60 days.

## Decisions

- **A person says which suppliers are covered.** The app does not guess from categories. "Not decided" is a state of its own and is counted.
- **A contract counts** when it was signed and has not ended by today, nor before the year of the deadline begins. A contract without an end date
  counts; whether it is enough under the law is a question on the checklist.
- **The reminder** stands on Today from 1 February until the contract is recorded, first in yellow, after 31 March in red.
- **Two new rules for a buyer's contract**: a payment term over 60 days (red) or over 30 for perishable food (yellow), and cancelling
  perishable food on less than 30 days' notice (yellow). They run only when the contract names Serbian law or none. The limits for food bind a
  buyer with significant bargaining power; the app does not know the turnovers, so the remark says it.
- **The sources are on the checklist**, with quotes from the text on the National Assembly's site. Everything is marked as a reading aid.

## Not decided here

- Foreign suppliers: the pages read do not say whether they are covered.
- The overview of the money terms (article 52), and the longer list of banned practices in articles 6 and 7.
- A check by a Serbian lawyer.
