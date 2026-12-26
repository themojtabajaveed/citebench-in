import sys
from pathlib import Path
sys.path.insert(0, ".")
from citebench.resolver import MetadataIndex
import scripts.run_live_eval as live
w = Path(sys.argv[1])
sc = MetadataIndex.from_jsonl(w / "sc_all.jsonl")
bom = MetadataIndex.from_jsonl(w / "hc_bombay.jsonl")
for o in live.run(sc, [bom]):
    if o.item.item_id in ("CBIN-DH-001", "CBIN-DH-002"):
        print(o.item.item_id, o.decision.label.value, "|", getattr(o.decision, "reason", ""))
