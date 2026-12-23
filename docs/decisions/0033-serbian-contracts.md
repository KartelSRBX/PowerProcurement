# 0033. Reading Serbian contracts

Status: accepted

## Context

The contract check of [ADR 0013](0013-legal-module.md) had English patterns only. A Serbian contract came out with no risks and with remarks such as "no
governing law" although the law was named: worse than no check.

## Decisions

- **One set of rules, two languages.** The rules, thresholds and advice stay the same. Only the reading of facts and the word patterns got Serbian
  forms, in `backend/app/legal/serbian.py` and next to the English ones in the playbook.
- **Fold, one letter for one letter.** Cyrillic and Latin with or without diacritics are written in plain Latin letters of the same length. Patterns run on
  that copy; the quote is cut from the original at the same place, so it is still word for word.
- **Silence is never the answer to a text that was not understood.** A contract in neither language gets one red remark, which also holds the order when
  sign-off is required.
- **Two invented contracts as the measure.** One with planted problems that must all be found, one sound that must stay quiet, each in three spellings.
  The remarks on the English test contracts did not change.

## Not decided here

- Ijekavian and Croatian wording, contracts of other countries, scanned contracts.
- A check by a Serbian lawyer. The wording was collected by the AI from common contract phrasing; real contracts will use phrases it misses. When the text refers
  to the law on obligations without naming a country, the law is shown as Serbian with the name of the act, because the neighbours have acts of the same name.
