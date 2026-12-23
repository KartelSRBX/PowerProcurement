# ruff: noqa: E501
"""Draft checklists for three regulations a buyer in Serbia meets: the EU carbon border adjustment mechanism
(CBAM), Serbian electronic invoicing (SEF) and the Serbian law on trade practices with suppliers of food and household goods.

Every line is DRAFT. Each one names the page it came from, whether that page is a primary source (the law, a
government or EU page) or a secondary one (a law firm, a consultancy, a news site), a short passage copied from
it, and the day the page was read. A date that does not come from a primary source says so on the line. Where
the pages read do not say something, the line says "not found" and asks a person to check; nothing is filled in
from memory. This is a reading aid for a buyer, not legal advice: the sources in the lines are what to check
against before relying on a date.

Pages read on CHECKED_ON, unless a line gives its own later day. The EUR-Lex pages of the regulations gave only their metadata, not the articles, so
CBAM statements rest on two law-firm and consultancy pages. The Serbian law and rulebook texts are PDF
attachments that were not opened; their gazette numbers and titles come from efaktura.gov.rs. The exception is
the amending law of August 2026: its adopted text was read on the National Assembly's site, as was the law on trade practices of 2026."""

CHECKED_ON = "2026-11-05"
READ_LAW_2026 = "2026-12-23"

PWC = "https://www.pwc.com/mt/en/publications/tax-legal/regulation-eu-2025-2083-simplifying-the-carbon-border-adjustment-mechanism-cbam.html"
REED = "https://www.reedsmith.com/our-insights/blogs/viewpoints/102lr9t/what-you-need-to-know-as-cbam-simplification-comes-into-effect/"
EURLEX = "https://eur-lex.europa.eu/eli/reg/2025/2083/oj"
LAW_2025 = "https://www.efaktura.gov.rs/tekst/9490/zakon-o-elektronskom-fakturisanju-04122025.php"
LAW_2026 = "https://www.efaktura.gov.rs/tekst/11017/zakon-o-izmenama-i-dopunama-zakona-o-elektronskom-fakturisanju-31082026.php"
LAW_2026_TEXT = (
    "https://www.parlament.gov.rs/upload/archive/files/lat/pdf/zakoni/14_saziv/2592-26%20-%20Lat..pdf"
)
TRADE_LAW = "https://www.parlament.gov.rs/upload/archive/files/lat/pdf/zakoni/14_saziv/1223-26-lat..pdf"
RULE_MAR = "https://www.efaktura.gov.rs/tekst/10123/pravilnik-o-izmenama-i-dopunama-pef-27032026.php"
CUSTOMS_ADVISER = "https://www.biljanatrifunovicifa.com/2026/10/usvojeno-povezivanje-sef-a-sa-carinskim-deklaracijama-sta-se-menja-za-uvoznike-i-izvoznike/"
RULE_AUG = "https://www.efaktura.gov.rs/tekst/10837/pravilnik-o-izmenama-i-dopunama-pef-01082026.php"
KPMG_LAW = "https://kpmg.com/us/en/taxnewsflash/news/2025/12/serbia-amendments-e-invoicing-law.html"
KPMG_APR = "https://kpmg.com/us/en/taxnewsflash/news/2026/04/serbia-rulebook-e-invoicing-amended.html"
KPMG_AUG = "https://kpmg.com/us/en/taxnewsflash/news/2026/08/serbia-amendments-e-invoicing-rulebook.html"
FISCAL = "https://www.fiscal-requirements.com/news/4560-serbia-has-postponed-the-sef-b2b-e-invoicing-reforms-until-the-end-of-2026"
EFAKTURA = "https://www.efaktura.gov.rs/"


def _i(
    key,
    area,
    title,
    detail,
    source,
    kind,
    quote,
    date=None,
    date_basis="none",
    ask=None,
    checked_on=CHECKED_ON,
):
    """date_basis: primary (the date is in a primary source) | secondary (only in a secondary source) |
    inferred (worked out from a rule, not stated) | none (no date on this line)."""
    return {
        "key": key, "area": area, "title": title, "detail": detail, "date": date, "date_basis": date_basis,
        "source_url": source, "source_kind": kind, "quote": quote, "checked_on": checked_on,
        "status": "draft", "ask": ask,
    }  # fmt: skip


ITEMS = [
    # ---- CBAM ----
    _i(
        "cbam-law",
        "cbam",
        "The rules in force are Regulation (EU) 2023/956 as amended by Regulation (EU) 2025/2083",
        "Check that your adviser works from the amended text; the articles themselves were not readable on EUR-Lex when this list was drafted.",
        EURLEX,
        "primary",
        "meta-eli:date_document 2025-10-08; meta-eli:first_date_entry_in_force 2025-10-20 (page metadata)",
        "2025-10-20",
        "primary",
    ),
    _i(
        "cbam-scope",
        "cbam",
        "Do you buy or import goods in CBAM scope?",
        "Cement, fertilisers, iron and steel, aluminium; electricity and hydrogen are also covered but are not helped by the 50 tonne threshold. Match your articles and tariff codes against Annex I of the Regulation.",
        PWC,
        "secondary",
        "Importers whose total annual imports of CBAM goods (iron and steel, aluminium, fertilisers, and cement) do not exceed 50 tonnes are exempt",
        ask="The full goods list in Annex I (the primary text) was not read: check your tariff codes against it.",
    ),
    _i(
        "cbam-definitive",
        "cbam",
        "The definitive period (certificates and surrender) started on 1 January 2026",
        "From that date importers must buy and surrender CBAM certificates for goods imported.",
        REED,
        "secondary",
        "The definitive regime, under which importers must purchase and surrender CBAM certificates, will start on January 1, 2026.",
        "2026-01-01",
        "secondary",
    ),
    _i(
        "cbam-threshold",
        "cbam",
        "The 50 tonne yearly threshold per importer",
        "Under 50 tonnes of CBAM goods a year (not electricity or hydrogen) there are no CBAM obligations. If the importer goes over 50 tonnes at any point in the year, all imports of that year are covered.",
        REED,
        "secondary",
        "If an importer exceeds the 50-tonne threshold at any point during the year, all imports for that year become subject to CBAM obligations.",
        ask="Who is the importer of record: you, your EU customer, or a customs agent? The threshold is per importer.",
    ),
    _i(
        "cbam-declarant",
        "cbam",
        "Authorised CBAM declarant status",
        "An importer established in a Member State has to apply for the status before importing; an application filed by 31 March 2026 allows imports to continue while the decision is pending.",
        PWC,
        "secondary",
        "Importers and indirect customs representatives who submit an application for authorisation by 31 March 2026 may continue importing goods in 2026",
        "2026-03-31",
        "secondary",
        ask="Whether this applies to you depends on who imports into the EU. Ask your EU importer or customs agent.",
    ),
    _i(
        "cbam-emissions",
        "cbam",
        "Emissions data from the supplier",
        "The importer needs the embedded emissions of each product. The drafting source named it as a requirement; the pages read for this list do not give the rule.",
        "https://www.coolset.com/academy/cbam-timeline-deadlines-phases-what-to-expect-2026",
        "secondary",
        "(cited in the 30-day plan document; this page was not fetched when the list was drafted)",
        ask="Not found in the pages read: ask what emissions data the supplier can give and in what format.",
    ),
    _i(
        "cbam-declaration",
        "cbam",
        "Annual CBAM declaration and surrender of certificates",
        "Both sources read say the annual declaration and the surrender are due by 30 September of the following year, which for goods imported in 2026 would be 30 September 2027. That date is worked out from the rule, no page states it for 2026, and earlier sources gave 31 May 2027 (the old deadline).",
        PWC,
        "secondary",
        "Authorised CBAM declarants must submit annual declarations by 30 September for the previous year.",
        "2027-09-30",
        "inferred",
        ask="Confirm the first deadline against Regulation (EU) 2025/2083 or the Commission's CBAM page.",
    ),
    _i(
        "cbam-sales",
        "cbam",
        "Certificate sales start in February 2027",
        "Certificates are bought through a central platform; those bought in 2027 are priced on the average 2026 EU ETS allowance price. Authorised declarants must hold at least 50% of the embedded emissions of goods imported since the start of the year (from 2027).",
        REED,
        "secondary",
        "Sales of CBAM certificates through the EU's central platform will now begin in February 2027",
        "2027-02",
        "secondary",
    ),
    # ---- Serbia: e-invoicing (SEF) ----
    _i(
        "sef-b2b",
        "rs_sef",
        "B2B invoices between VAT payers go through the SEF system",
        "Serbia has required B2B e-invoicing in the SEF system since 1 January 2023 (B2G earlier, in 2022).",
        FISCAL,
        "secondary",
        "Serbia has required B2B e-invoicing through the Sistem E-Faktura (SEF) since 1 January 2023",
        "2023-01-01",
        "secondary",
        ask="The Ministry of Finance page with the original date was not found: check it on efaktura.gov.rs.",
    ),
    _i(
        "sef-law-2025",
        "rs_sef",
        "Law amendments of December 2025 (Službeni glasnik RS 109/2025)",
        "Published on 4 December 2025 (efaktura.gov.rs). A consultancy reports they took effect on 12 December 2025 and apply to tax periods starting after 31 March 2026, with the preliminary VAT return provisions applying from entry into force. They concern e-invoices for retail supply, the system, and preliminary VAT returns.",
        LAW_2025,
        "primary",
        "...109 од 4. децембра 2025.",
        "2025-12-04",
        "primary",
        ask="The in-force and application dates (12 Dec 2025; periods after 31 Mar 2026) are from KPMG, not from the law text.",
    ),
    _i(
        "sef-law-2026",
        "rs_sef",
        "A further amending law (Službeni glasnik RS 80/2026)",
        "efaktura.gov.rs lists it under 31 August 2026. Its adopted text says it applies from 1 January 2027, with later dates for some provisions. For an importer the new part is the lists of customs declarations in SEF: see the next two lines.",
        LAW_2026,
        "primary",
        'Закон о изменама и допунама Закона о електронском фактурисању ("Службени гласник РС", број 80/2026)',
        "2026-08-31",
        "primary",
        ask="Only the provisions on customs declarations and the final provisions were read here: have your accountant go through the rest.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "sef-customs-import",
        "rs_sef",
        "Lists of customs declarations for imports appear in SEF",
        "From 1 January 2027 a SEF user gets access in the system to a list of customs declarations for the import of goods, made from the declarations themselves (new article 4v). Agree who in the company compares that list with the supplier invoices, the customs documents and the VAT records.",
        LAW_2026_TEXT,
        "primary",
        "pristupom listi carinskih deklaracija za uvoz, odnosno dopremanje dobara ... primenjivaće se od 1. januara 2027. godine",
        "2027-01-01",
        "primary",
        ask="What the list contains is set by a by-law due within six months of the law's entry into force: check whether it is out. A tax adviser's page says no manual entry of declarations is required ("
        + CUSTOMS_ADVISER
        + "); confirm that with your accountant.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "sef-customs-export",
        "rs_sef",
        "Lists of customs declarations for exports appear in SEF",
        "The provisions on the list of customs declarations for the export of goods apply later than the rest of the law, from 1 July 2027. Not relevant if you do not export.",
        LAW_2026_TEXT,
        "primary",
        "odredaba o listi carinskih deklaracija za izvoz, odnosno otpremanje dobara, koje će se primenjivati od 1. jula 2027. godine",
        "2027-07-01",
        "primary",
        ask="Check the by-law on the content of the list before the date.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "sef-rulebook-mar",
        "rs_sef",
        "Rulebook amendment of 27 March 2026 (Službeni glasnik RS 30/2026-23)",
        "A consultancy reports it applies to tax periods from 1 April 2026: an e-invoice is needed when an advance payment is received on the day of supply; tax category N (annulment) shows negative amounts; electronic recording of VAT is mandatory when no e-invoice was issued for retail supply.",
        RULE_MAR,
        "primary",
        'Правилник о изменама и допунама Правилника о електронском фактурисању ("Службени гласник РС", бр. 30/2026-23)',
        "2026-03-27",
        "primary",
        ask="The content and the 1 April 2026 date are from KPMG ("
        + KPMG_APR
        + "), not from the rulebook text.",
    ),
    _i(
        "sef-rulebook-aug",
        "rs_sef",
        "Rulebook amendment of 1 August 2026 (Službeni glasnik RS 71/2026)",
        "A consultancy reports it took effect on 1 August 2026, except the preliminary VAT return in SEF, which applies to tax periods beginning after 31 December 2026.",
        RULE_AUG,
        "primary",
        'Правилник о изменама и допунама Правилника о електронском фактурисању ("Службени гласник РС", бр. 71/2026)',
        "2026-08-01",
        "primary",
        ask="The effective dates are from KPMG ("
        + KPMG_AUG
        + "), not from the rulebook text. The preliminary VAT return date (after 31 Dec 2026) is secondary.",
    ),
    _i(
        "sef-format",
        "rs_sef",
        "Invoice format: UBL 2.1 with the Serbian customisation of EN 16931-1",
        "efaktura.gov.rs publishes the customised specification, XML examples in UBL 2.1 and the VAT categories for e-invoices. Your accounting software or intermediary must produce that format.",
        EFAKTURA,
        "primary",
        "Ажурирана спецификација прилагођене примене стандарда EN 16931-1 за електронске фактуре у унутрашњем промету у Републици Србији",
        ask="The mandatory fields and VAT category codes were not read: take them from the published specification.",
    ),
    _i(
        "sef-foreign",
        "rs_sef",
        "Foreign suppliers and imports",
        "Whether invoices from foreign suppliers go through SEF was not found in the pages read. Do not assume either way. For the customs declarations of imports see the lines on the law of August 2026.",
        FISCAL,
        "secondary",
        "(no statement found; a news item mentions new import VAT reporting obligations added in 2025)",
        ask="Ask your accountant how invoices from EU suppliers and import VAT are handled.",
    ),
    _i(
        "sef-deadlines",
        "rs_sef",
        "Deadlines to approve or reject an incoming invoice in SEF",
        "No number of days was found in the pages read. One news item says the input VAT declaration deadline was extended from 10 to 12 days after the invoice date; this was not confirmed in a primary source.",
        FISCAL,
        "secondary",
        "Input VAT declaration deadline extended from 10 to 12 days after the invoice date.",
        ask="Not confirmed: check the law and rulebook for the approval and rejection periods.",
    ),
    # ---- law on trade practices ----
    _i(
        "trade-scope",
        "rs_trade",
        "Do you buy food, household chemicals, paper goods, cosmetics or diapers?",
        "Also covered: agricultural products, plant protection and nutrition products, soil improvers. If you do, mark the suppliers of these goods as covered on the Suppliers page. Payments by public health, education, social care and correctional institutions are left out.",
        TRADE_LAW,
        "primary",
        "i to: kućna hemija, papirna i kuhinjska galanterija, lična higijena i kozmetika i pelene;",
        ask="The Government may still specify the list of products. The law speaks of trade in Serbia; whether a foreign supplier is covered was not found: ask a lawyer.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "trade-contract",
        "rs_trade",
        "A written contract with each of these suppliers by 31 March",
        "Every year, from 2027. The size of the buyer does not matter. Later is allowed with a new supplier and before the first delivery of a new product; a supplier of agricultural products may accept the buyer's general terms instead. The fine for a company is 300,000 RSD, for the responsible person 50,000 RSD.",
        TRADE_LAW,
        "primary",
        "Ugovor između kupca i snabdevača zaključuje se u pisanoj formi najkasnije do 31. marta tekuće godine",
        "2027-03-31",
        "inferred",
        ask="The law says 31 March of the current year and applies this from 1 January 2027; the first deadline is worked out from that. Ask whether a contract signed earlier without an end date is enough.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "trade-overview",
        "rs_trade",
        "An overview of the money terms goes with the contract",
        "Prices, benefits, fees, penalties and other amounts in one overview, renewed when a change touches them. Fees and penalties have to be clear and set in advance, as a percentage or an amount per unit.",
        TRADE_LAW,
        "primary",
        "Ugovorne strane su dužne da izrade pregled finansijskih elemenata ugovora iz člana 3. ovog zakona.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "trade-payment",
        "rs_trade",
        "Payment within 30 days for perishable food, 60 days for other food",
        "Counted from the end of the delivery period or from the invoice date, whichever is later. The limits bind a buyer with significant bargaining power, which is presumed from turnover in Serbia: above 2 million EUR when the supplier has up to 2 million, above 10 million when the supplier has up to 10 million, and so on. The contract check in Legal marks longer terms.",
        TRADE_LAW,
        "primary",
        "ostale poljoprivredne i prehrambene proizvode u roku dužem od 60 dana",
        ask="Compare your turnover with each supplier's. The general limit of 60 days between Serbian companies comes from another law and applies to everyone.",
        checked_on=READ_LAW_2026,
    ),
    _i(
        "trade-cancel",
        "rs_trade",
        "No cancelling of perishable food less than 30 days before delivery",
        "This concerns cancelling the whole order, for a buyer with significant bargaining power.",
        TRADE_LAW,
        "primary",
        "otkazivanje u celosti naručenih kvarljivih poljoprivrednih i prehrambenih proizvoda u roku kraćem od 30 dana",
        checked_on=READ_LAW_2026,
    ),
]

AREAS = {
    "cbam": "EU carbon border adjustment mechanism (CBAM)",
    "rs_sef": "Serbian electronic invoicing (SEF)",
    "rs_trade": "Serbian law on trade practices (food and household goods)",
}
STATES = ("todo", "done", "not_applicable")
BASES = ("primary", "secondary", "inferred", "none")
