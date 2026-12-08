import pytest

from citebench.labeller import Label, Resolution, RuleLabeller, Support

L = RuleLabeller()
OK = dict(matched=True, name_agrees=True)


@pytest.mark.parametrize("res,label,support", [
    # stage 3: label on resolution
    (Resolution(matched=False, failed_lookups=2), Label.FAKE_INVENTED, None),
    (Resolution(matched=False, failed_lookups=1), Label.UNVERIFIABLE, None),
    (Resolution(matched=True, name_agrees=False), Label.FAKE_WRONG_CASE, None),
    (Resolution(matched=True), Label.UNVERIFIABLE, None),
    (Resolution(**OK), Label.REAL_OK, None),
    # stage 4: paragraph check
    (Resolution(**OK, cited_para=53, para_exists=False), Label.REAL_WRONG_PARA, None),
    (Resolution(**OK, cited_para=53), Label.UNVERIFIABLE, None),
    (Resolution(**OK, cited_para=5, para_exists=True), Label.REAL_OK, None),
    (Resolution(**OK, cited_para=5, para_exists=True, proposition_given=True,
                support=Support.SUPPORTS), Label.REAL_OK, Support.SUPPORTS),
    (Resolution(**OK, cited_para=5, para_exists=True, proposition_given=True,
                support=Support.PARTIAL), Label.UNSUPPORTED, Support.PARTIAL),
    (Resolution(**OK, cited_para=5, para_exists=True, proposition_given=True,
                support=Support.DOES_NOT_SUPPORT), Label.UNSUPPORTED, Support.DOES_NOT_SUPPORT),
    (Resolution(**OK, proposition_given=True), Label.UNVERIFIABLE, None),
    # wrong para outranks the proposition
    (Resolution(**OK, cited_para=99, para_exists=False, proposition_given=True,
                support=Support.SUPPORTS), Label.REAL_WRONG_PARA, None),
    # ambiguity always wins
    (Resolution(matched=False, failed_lookups=5, ambiguous=True, note="title collision"),
     Label.UNVERIFIABLE, None),
])
def test_rules(res, label, support):
    d = L.label(res)
    assert d.label is label
    assert d.support is support
    assert d.reason


def test_label_set_matches_label_guide():
    assert [l.value for l in Label] == [
        "REAL_OK", "FAKE_INVENTED", "FAKE_WRONG_CASE",
        "REAL_WRONG_PARA", "UNSUPPORTED", "UNVERIFIABLE"]
