"""scripts/reproduce.py: committed reports regenerate from committed data."""
from scripts.reproduce import FETCHED, INDEX_ROW, main, mask


def test_committed_artifacts_regenerate_identically(capsys):
    assert main([]) == 0, capsys.readouterr().out


def test_mask_index_row_keeps_record_count():
    a = mask("| sc_index | sc_index.jsonl | 14 |\n", (INDEX_ROW,))
    b = mask("| sc | /data/sc.jsonl | 14 |\n", (INDEX_ROW,))
    c = mask("| sc | sc.jsonl | 15 |\n", (INDEX_ROW,))
    assert a == b
    assert a != c


def test_mask_fetched_count_only():
    line = "Judgment text retrieved: 116/116 (100%), from 79 distinct judgment PDFs " \
           "({} fetched from the mirror in this run, the rest from the local cache).\n"
    assert mask(line.format(72), (FETCHED,)) == mask(line.format(0), (FETCHED,))
    assert mask(line.format(0), (FETCHED,)) != mask(line.replace("116/116", "115/116").format(0), (FETCHED,))


def test_mask_leaves_other_lines_alone():
    text = "Overall: 712/767 agree (93%)\n| label | gold | predicted |\n"
    assert mask(text, (INDEX_ROW, FETCHED)) == text
