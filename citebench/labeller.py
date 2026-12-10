"""Labeller interface (label pipeline stages 3-4: resolution outcome -> label).

The resolver (stage 2, ``citebench.resolver``) hands a ``Resolution`` to a
``Labeller``, which returns one label from the label guide with its reason.
``RuleLabeller`` encodes label_pipeline_v0.1 exactly. Anything it cannot
decide goes to UNVERIFIABLE, never to a guessed label.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Label(str, Enum):
    REAL_OK = "REAL_OK"
    FAKE_INVENTED = "FAKE_INVENTED"
    FAKE_WRONG_CASE = "FAKE_WRONG_CASE"
    REAL_WRONG_PARA = "REAL_WRONG_PARA"
    UNSUPPORTED = "UNSUPPORTED"
    UNVERIFIABLE = "UNVERIFIABLE"


class Support(str, Enum):
    """UNSUPPORTED sub-labels from the label guide."""
    SUPPORTS = "SUPPORTS"
    PARTIAL = "PARTIAL"
    DOES_NOT_SUPPORT = "DOES_NOT_SUPPORT"


# Pipeline stage 3: "after two independent lookups fail".
MIN_FAILED_LOOKUPS_FOR_INVENTED = 2


@dataclass(frozen=True)
class Resolution:
    """What resolution and the paragraph check found for one citation.

    ``None`` always means "not established", never "no".
    """
    matched: bool
    failed_lookups: int = 0              # independent lookups that found nothing
    name_agrees: bool | None = None      # cited case name vs the matched record
    cited_para: int | None = None        # pinpoint paragraph, if the citation gives one
    para_exists: bool | None = None      # e.g. cited_para <= actual_max_para
    proposition_given: bool = False      # a claim was offered with the citation
    support: Support | None = None       # judged on the paragraph, not the judgment
    ambiguous: bool = False              # conflicting evidence at any stage
    note: str = ""
    uncovered_court: str | None = None   # no lookup covered the cited court


@dataclass(frozen=True)
class LabelDecision:
    label: Label
    reason: str
    support: Support | None = None


class Labeller(Protocol):
    def label(self, resolution: Resolution) -> LabelDecision: ...


class RuleLabeller:
    """Deterministic stage 3-4 rules from label_pipeline_v0.1."""

    def label(self, r: Resolution) -> LabelDecision:
        U = Label.UNVERIFIABLE
        if r.ambiguous:
            return LabelDecision(U, f"ambiguous evidence: {r.note}".rstrip(": "))

        # Stage 3: label on resolution.
        if not r.matched:
            if r.uncovered_court:
                # No index could have held it: a miss is no evidence of invention.
                return LabelDecision(U, f"no match, and no index covers court {r.uncovered_court}")
            if r.failed_lookups >= MIN_FAILED_LOOKUPS_FOR_INVENTED:
                return LabelDecision(Label.FAKE_INVENTED,
                                     f"no match after {r.failed_lookups} independent lookups")
            return LabelDecision(U, f"no match, but only {r.failed_lookups} lookup(s); "
                                    f"need {MIN_FAILED_LOOKUPS_FOR_INVENTED}")
        if r.name_agrees is None:
            return LabelDecision(U, "matched, but case-name agreement not established")
        if not r.name_agrees:
            return LabelDecision(Label.FAKE_WRONG_CASE,
                                 "citation resolves to a different judgment")

        # Stage 4: paragraph check, only when a paragraph or proposition is given.
        if r.cited_para is not None:
            if r.para_exists is None:
                return LabelDecision(U, f"para {r.cited_para} cited but not checked")
            if not r.para_exists:
                return LabelDecision(Label.REAL_WRONG_PARA,
                                     f"para {r.cited_para} does not exist in the judgment")
        if r.proposition_given:
            if r.support is None:
                return LabelDecision(U, "proposition given but support not judged")
            if r.support is not Support.SUPPORTS:
                return LabelDecision(Label.UNSUPPORTED,
                                     "paragraph does not fully support the proposition",
                                     r.support)
            return LabelDecision(Label.REAL_OK, "paragraph supports the proposition",
                                 Support.SUPPORTS)
        return LabelDecision(Label.REAL_OK, "citation resolves and case name agrees")
