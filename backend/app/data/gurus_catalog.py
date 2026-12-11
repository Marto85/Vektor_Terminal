"""Catálogo curado de gurús e inversores institucionales (SEC 13F-HR verificados) por estilo de inversión."""

from typing import TypedDict


class GuruEntry(TypedDict):
    cik: str
    fund_name: str
    manager_name: str
    category: str  # "garp" | "value" | "aggressive_growth" | "other"


GURU_CATEGORIES: list[dict[str, str]] = [
    {
        "id": "garp",
        "title": "GARP",
        "subtitle": "Long-term compounders, low turnover, quality bias",
    },
    {
        "id": "value",
        "title": "Valor",
        "subtitle": "Deep value, margin of safety, contrarian bets",
    },
    {
        "id": "aggressive_growth",
        "title": "Crecimiento agresivo",
        "subtitle": "High-conviction, concentrated, emerging disruptors",
    },
    {
        "id": "other",
        "title": "Otro",
        "subtitle": "Activist, macro, and multi-strategy managers",
    },
]

GURUS_CATALOG: list[GuruEntry] = [
    # =========================================================================
    # GARP — Long-term compounders, low turnover, quality bias
    # =========================================================================
    {"cik": "0001067983", "fund_name": "Berkshire Hathaway Inc.", "manager_name": "Warren Buffett", "category": "garp"},
    {"cik": "0002026053", "fund_name": "Pershing Square Capital Management, L.P.", "manager_name": "Bill Ackman", "category": "garp"},
    {"cik": "0001167483", "fund_name": "Tiger Global Management, L.L.C.", "manager_name": "Chase Coleman", "category": "garp"},
    {"cik": "0001569205", "fund_name": "Fundsmith LLP", "manager_name": "Terry Smith", "category": "garp"},
    {"cik": "0001135730", "fund_name": "Coatue Management L.L.C.", "manager_name": "Philippe Laffont", "category": "garp"},
    {"cik": "0001484150", "fund_name": "Lindsell Train Limited", "manager_name": "Nick Train & Michael Lindsell", "category": "garp"},
    {"cik": "0001061165", "fund_name": "Lone Pine Capital, L.L.C.", "manager_name": "Stephen Mandel", "category": "garp"},
    {"cik": "0001112520", "fund_name": "Akre Capital Management, LLC", "manager_name": "Chuck Akre", "category": "garp"},
    {"cik": "0001103804", "fund_name": "Viking Global Investors LP", "manager_name": "Andreas Halvorsen", "category": "garp"},
    {"cik": "0001647251", "fund_name": "TCI Fund Management Limited", "manager_name": "Chris Hohn", "category": "garp"},
    {"cik": "0001034524", "fund_name": "Polen Capital Management, LLC", "manager_name": "Dan Davidowitz", "category": "garp"},
    {"cik": "0001720792", "fund_name": "Ruane, Cunniff & Goldfarb L.P. (Sequoia)", "manager_name": "Arman Gokgol-Kline", "category": "garp"},
    {"cik": "0001798849", "fund_name": "Durable Capital Partners LP", "manager_name": "Henry Ellenbogen", "category": "garp"},

    # =========================================================================
    # VALOR — Deep value, margin of safety, contrarian bets
    # =========================================================================
    {"cik": "0001061768", "fund_name": "The Baupost Group, L.L.C.", "manager_name": "Seth Klarman", "category": "value"},
    {"cik": "0001079114", "fund_name": "Greenlight Capital, Inc.", "manager_name": "David Einhorn", "category": "value", "historical_only": True},
    {"cik": "0001549575", "fund_name": "Dalal Street, LLC (Pabrai Funds)", "manager_name": "Mohnish Pabrai", "category": "value"},
    {"cik": "0001709323", "fund_name": "Himalaya Capital, L.L.C.", "manager_name": "Li Lu", "category": "value"},
    {"cik": "0001510387", "fund_name": "Gotham Asset Management, LLC", "manager_name": "Joel Greenblatt", "category": "value"},
    {"cik": "0001358706", "fund_name": "Abrams Capital, L.L.C.", "manager_name": "David Abrams", "category": "value"},
    {"cik": "0000905567", "fund_name": "Yacktman Asset Management LP", "manager_name": "Stephen Yacktman", "category": "value"},
    {"cik": "0000807985", "fund_name": "Southeastern Asset Management (Longleaf)", "manager_name": "Mason Hawkins", "category": "value"},
    {"cik": "0001027796", "fund_name": "Pzena Investment Management, LLC", "manager_name": "Richard Pzena", "category": "value"},
    {"cik": "0001649339", "fund_name": "Scion Asset Management, LLC", "manager_name": "Michael Burry", "category": "value", "historical_only": True},
    {"cik": "0000949509", "fund_name": "Oaktree Capital Management, L.P.", "manager_name": "Howard Marks", "category": "value", "historical_only": True},
    {"cik": "0000915191", "fund_name": "Fairfax Financial Holdings Ltd.", "manager_name": "Prem Watsa", "category": "value"},
    {"cik": "0000813917", "fund_name": "Harris Associates L.P. (Oakmark)", "manager_name": "Bill Nygren", "category": "value"},
    {"cik": "0001056831", "fund_name": "Fairholme Capital Management LLC", "manager_name": "Bruce Berkowitz", "category": "value"},
    {"cik": "0001099281", "fund_name": "Third Avenue Management LLC", "manager_name": "Marty Whitman (legado)", "category": "value"},
    {"cik": "0001553733", "fund_name": "Brave Warrior Advisors, LLC", "manager_name": "Glenn Greenberg", "category": "value"},
    {"cik": "0001418814", "fund_name": "ValueAct Holdings, L.P.", "manager_name": "Mason Morfit", "category": "value"},

    # =========================================================================
    # CRECIMIENTO AGRESIVO — High-conviction, concentrated, emerging disruptors
    # =========================================================================
    {"cik": "0001088875", "fund_name": "Baillie Gifford & Co.", "manager_name": "Tom Slater / Lawrence Burns", "category": "aggressive_growth"},
    {"cik": "0001697748", "fund_name": "ARK Investment Management LLC", "manager_name": "Cathie Wood", "category": "aggressive_growth"},
    {"cik": "0001387322", "fund_name": "Whale Rock Capital Management LLC", "manager_name": "Alex Sacerdote", "category": "aggressive_growth"},
    {"cik": "0001602189", "fund_name": "Dragoneer Investment Group, LLC", "manager_name": "Marc Stad", "category": "aggressive_growth"},
    {"cik": "0001578684", "fund_name": "Abdiel Capital Advisors, LP", "manager_name": "Colin Moran", "category": "aggressive_growth"},
    {"cik": "0001340807", "fund_name": "Bares Capital Management, Inc.", "manager_name": "Brian Bares", "category": "aggressive_growth", "historical_only": True},
    {"cik": "0001537530", "fund_name": "SCGE Management, L.P. (Sequoia Heritage)", "manager_name": "Keith Canton", "category": "aggressive_growth"},
    {"cik": "0001766908", "fund_name": "ShawSpring Partners, LLC", "manager_name": "Dennis Hong", "category": "aggressive_growth"},
    {"cik": "0001777813", "fund_name": "Atreides Management, LP", "manager_name": "Gavin Baker", "category": "aggressive_growth"},

    # =========================================================================
    # OTRO — Activist, macro, and multi-strategy managers
    # =========================================================================
    {"cik": "0001350694", "fund_name": "Bridgewater Associates, LP", "manager_name": "Ray Dalio / Nir Bar Dea", "category": "other"},
    {"cik": "0001029160", "fund_name": "Soros Fund Management, L.L.C.", "manager_name": "George Soros / Dawn Fitzpatrick", "category": "other"},
    {"cik": "0001037389", "fund_name": "Renaissance Technologies LLC", "manager_name": "Peter Brown / Jim Simons (legado)", "category": "other"},
    {"cik": "0001791786", "fund_name": "Elliott Investment Management L.P.", "manager_name": "Paul Singer", "category": "other"},
    {"cik": "0001273087", "fund_name": "Millennium Management LLC", "manager_name": "Israel Englander", "category": "other"},
    {"cik": "0001536411", "fund_name": "Duquesne Family Office LLC", "manager_name": "Stanley Druckenmiller", "category": "other"},
    {"cik": "0001167557", "fund_name": "AQR Capital Management, LLC", "manager_name": "Cliff Asness", "category": "other"},
    {"cik": "0001656456", "fund_name": "Appaloosa Management, L.P.", "manager_name": "David Tepper", "category": "other"},
    {"cik": "0001179392", "fund_name": "Two Sigma Investments, LP", "manager_name": "John Overdeck & David Siegel", "category": "other"},
    {"cik": "0001040273", "fund_name": "Third Point LLC", "manager_name": "Daniel Loeb", "category": "other"},
    {"cik": "0001423053", "fund_name": "Citadel Advisors LLC", "manager_name": "Ken Griffin", "category": "other"},
    {"cik": "0000921669", "fund_name": "Icahn Enterprises L.P.", "manager_name": "Carl Icahn", "category": "other"},
    {"cik": "0001009207", "fund_name": "D. E. Shaw & Co., L.P.", "manager_name": "David Shaw", "category": "other"},
    {"cik": "0001517137", "fund_name": "Starboard Value LP", "manager_name": "Jeffrey Smith", "category": "other"},
    {"cik": "0001595888", "fund_name": "Jane Street Group, LLC", "manager_name": "Jane Street (Quant)", "category": "other"},
]

GURUS_BY_CIK: dict[str, GuruEntry] = {g["cik"]: g for g in GURUS_CATALOG}
