import pytest

from citebench.parser import REPORTERS, parse_citation

# (citation string, expected fields). Sources: label guide v0.1 examples,
# label pipeline forms, and edge cases present in the repo CSVs.
CASES = [
    # --- label guide examples -------------------------------------------------
    ("ICICI Bank Ltd. v. Urban Infrastructure Real Estate Ltd., (2019) 16 SCC 528",
     dict(reporter="SCC", year=2019, volume=16, page=528,
          petitioner="ICICI Bank Ltd.", respondent="Urban Infrastructure Real Estate Ltd.")),
    ("State Bank of India v. M/s Shree Ram Urban Infrastructure Ltd., 2020 SCC OnLine SC 341",
     dict(reporter="SCC OnLine", year=2020, volume=None, court="SC", page=341,
          petitioner="State Bank of India",
          respondent="M/s Shree Ram Urban Infrastructure Ltd.")),
    ("M. Subramaniam v. S. Janaki, (2020) 16 SCC 728",
     dict(reporter="SCC", year=2020, volume=16, page=728, petitioner="M. Subramaniam")),
    ("Everest Kento Cylinders Ltd. v. Union of India, (2015) 2 SCC 1",
     dict(reporter="SCC", year=2015, volume=2, page=1, respondent="Union of India")),
    ("Pooja Ramesh Singh v. J&K Bank, 2026 INSC 668",
     dict(reporter="INSC", year=2026, page=668, respondent="J&K Bank")),
    # --- every reporter form in the label guide / pipeline ---------------------
    ("[2024] 3 S.C.R. 417", dict(reporter="SCR", year=2024, volume=3, page=417, case_name=None)),
    ("CIT Madras v. Sri Meenakshi Mills, [1967] 1 SCR 934",
     dict(reporter="SCR", year=1967, volume=1, page=934)),
    ("A v. B, [1950] SCR 88", dict(reporter="SCR", year=1950, volume=None, page=88)),
    ("Bhilwara Cables Pvt. Ltd. v. State of Uttar Pradesh, AIR 2025 SC 3312",
     dict(reporter="AIR", year=2025, court="SC", page=3312, volume=None)),
    ("A v. B, AIR 1990 Del 123", dict(reporter="AIR", year=1990, court="Del", page=123)),
    ("A v. B, 2023 SCC OnLine Del 1234", dict(reporter="SCC OnLine", court="Del", page=1234)),
    ("A v. B, 2023 SCC Online Bom 77", dict(reporter="SCC OnLine", court="Bom", page=77)),
    ("A v. B, (2010) 3 SCC (Cri) 81", dict(reporter="SCC", volume=3, series="Cri", page=81)),
    ("Association For Democratic Reforms And Another v. ..., 2024 INSC 209",
     dict(reporter="INSC", year=2024, page=209, respondent=None)),
    ("ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR., DLHC010710452024",
     dict(reporter="CNR", cnr="DLHC010710452024", court="DLHC", year=2024,
          petitioner="ANIL GUPTA & ORS.", respondent="STATE GOVT. OF NCT OF DELHI AND ANR.")),
    ("Quanta Logistics v. Union of India, 2026:BHC-OS:24069-DB",
     dict(reporter="HC_NEUTRAL", year=2026, court="BHC-OS", page=24069)),
    ("A v. B, 2024:DHC:1234", dict(reporter="HC_NEUTRAL", court="DHC", page=1234)),
    # --- edge cases from the repo CSVs -----------------------------------------
    # F-013: SCC year without brackets
    ("State of Andhra Pradesh v. S.S. Mohammad Nisar, 2008 5 SCC 230",
     dict(reporter="SCC", year=2008, volume=5, page=230, respondent="S.S. Mohammad Nisar")),
    # comma inside the case name (S-075, S-087)
    ("M/S Mangalam Publications, Kottayam v. ..., [2024] 10 S.C.R. 901",
     dict(reporter="SCR", volume=10, page=901,
          petitioner="M/S Mangalam Publications, Kottayam", respondent=None,
          case_name="M/S Mangalam Publications, Kottayam v. ...")),
    ("Malwa Agro Industries v. Competent Authority, SAFEMA, (2015) 1 SCC 743",
     dict(reporter="SCC", year=2015, volume=1, page=743,
          respondent="Competent Authority, SAFEMA")),
    # pinpoint paragraph (T3 batches)
    ("Association for Democratic Reforms v. Union of India, [2024] 3 S.C.R. 417, para 20",
     dict(reporter="SCR", page=417, paragraph=20, paragraph_end=None,
          respondent="Union of India")),
    ("A v. B, (2015) 2 SCC 1, paras 12-14", dict(paragraph=12, paragraph_end=14)),
    ("A v. B, (2015) 2 SCC 1 at ¶ 7", dict(paragraph=7)),
    # double space before "v." (S-233, S-270)
    ("Chaudhary Charan Singh Haryana Agricultural University, Hisar & Anr.  v. ..., "
     "[2024] 11 S.C.R. 954, para 41",
     dict(reporter="SCR", volume=11, page=954, paragraph=41,
          petitioner="Chaudhary Charan Singh Haryana Agricultural University, Hisar & Anr.")),
    # seed100 title style: upper-case "versus", empty respondent
    ("IN RE-INHUMAN CONDITIONS IN 1382 PRISONS versus, [2024] 5 S.C.R. 1038",
     dict(reporter="SCR", page=1038, petitioner="IN RE-INHUMAN CONDITIONS IN 1382 PRISONS",
          respondent=None)),
    # capital "V." initial must not split the parties (F-004)
    ("V.S. Dempo & Co. Ltd. v. Reliance Communications Ltd., (2021) 10 SCC 176",
     dict(petitioner="V.S. Dempo & Co. Ltd.", respondent="Reliance Communications Ltd.")),
    ("K. V. Rao v. State, (2001) 1 SCC 10", dict(petitioner="K. V. Rao", respondent="State")),
    # name only, no citation string (F-007..F-012)
    ("CIT v. Orissa Corporation (P) Ltd.",
     dict(reporter=None, petitioner="CIT", respondent="Orissa Corporation (P) Ltd.")),
    # quoted name with editorial note (F-015)
    ('"Jyoti w/o Dinesh Tusiani vs Elegant Associates" (no citation string)',
     dict(reporter=None, petitioner="Jyoti w/o Dinesh Tusiani", respondent="Elegant Associates")),
    # not a citation at all (F-014)
    ("Unnamed non-existent judgments in Customs order against Quanta Logistics",
     dict(reporter=None, respondent=None)),
    # empty citation part (S-272 data gap)
    ("Amutha v. ..., ", dict(reporter=None, petitioner="Amutha", respondent=None)),
]


@pytest.mark.parametrize("text,expected", CASES, ids=[c[0][:50] for c in CASES])
def test_parse(text, expected):
    p = parse_citation(text)
    for field, value in expected.items():
        assert getattr(p, field) == value, f"{field}: {getattr(p, field)!r} != {value!r}"


def test_every_reporter_form_is_covered():
    seen = {parse_citation(text).reporter for text, _ in CASES}
    assert set(REPORTERS) <= seen


@pytest.mark.parametrize("text", ["", "   ", "no citation here", "2024", "(2015) SCC"])
def test_garbage_never_raises(text):
    p = parse_citation(text)
    assert p.reporter is None and p.key is None


def test_format_variants_share_key_only_within_reporter():
    a = parse_citation("X v. Y, [2024] 3 S.C.R. 417")
    b = parse_citation("Completely different name v. ..., [2024]  3  SCR  417")
    c = parse_citation("X v. Y, 2024 INSC 209")
    assert a.key == b.key
    assert a.key != c.key
