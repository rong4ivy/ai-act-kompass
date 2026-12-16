"""Evaluation-set helper.

    python eval/split.py --stats     items per split, kind and language
    python eval/split.py --review    print every item with the text of its evidence (for checking)
    python eval/split.py --freeze    record the test split's fingerprint in eval/FROZEN.sha256
"""

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kompass.evaldata import freeze_hashes, load_qa, load_risk, split_of  # noqa: E402

QA, RISK, FROZEN = ROOT / "eval/qa.jsonl", ROOT / "eval/risk.jsonl", ROOT / "eval/FROZEN.sha256"


def main(arg: str) -> None:
    qa, risk = load_qa(QA), load_risk(RISK)
    if arg == "--freeze":
        FROZEN.write_text("".join(f"{k} {v}\n" for k, v in freeze_hashes(qa, risk).items()))
        print(FROZEN.read_text(), end="")
    elif arg == "--stats":
        print("qa  ", Counter((split_of(i), i.kind) for i in qa))
        print("risk", Counter((split_of(i), i.variant) for i in risk))
        print("verified:", sum(i.verified for i in qa), "/", len(qa), "qa;",
              sum(i.verified for i in risk), "/", len(risk), "risk")
    elif arg == "--review":
        from kompass.corpus import Corpus

        corpus = Corpus.load(ROOT / "data/corpus")
        for i in qa:
            print(f"\n[{split_of(i)}] {i.id} ({i.kind}, verified={i.verified})\nQ: {i.question}")
            print("expected:", "; ".join(i.key_points) or "-")
            for evidence_set in i.evidence:
                for uid in evidence_set:
                    print(f"  {uid}: {corpus.get(uid, i.lang).text[:300]}")
        for r in risk:
            print(f"\n[{split_of(r)}] {r.id} ({r.variant}, verified={r.verified})\n{r.description}")
            print("answers:", [a["a"] for a in r.answers], "| gold:", r.gold_category,
                  "| also ok:", r.acceptable, "| key:", r.key_provisions)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
