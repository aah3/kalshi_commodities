"""The news risk factors. A new factor is a new entry in ``FACTORS``; no other code changes.

``about`` and ``never`` filter headlines before any scoring. A headline must match every pattern in ``about``.
``premises`` describe what the factor measures. A headline's score is its average similarity to them.
``rewordings`` say the same thing in other words. They only check that the wording does not matter.
``easing`` describes the opposite, to tell escalation from de-escalation.

Families are never mixed. "supply" factors measure a threat to supply, whose price effect differs by commodity.
"demand" factors have a direction: ``bullish`` is +1 when more of the factor should lift prices, -1 when it should
lower them, and 0 when the factor makes no such claim.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Factor:
    name: str
    title: str
    family: str  # "supply" or "demand"
    about: tuple[str, ...]
    premises: tuple[str, ...]
    rewordings: tuple[tuple[str, ...], ...]
    easing: tuple[str, ...]
    never: str = ""
    bullish: int = 0

    def __post_init__(self):
        if self.family not in ("supply", "demand"):
            raise ValueError(f"{self.name}: family must be supply or demand")
        if self.family == "supply" and self.bullish:
            raise ValueError(f"{self.name}: a supply factor has no single price direction")
        if self.family == "demand" and not self.bullish:
            raise ValueError(f"{self.name}: a demand factor needs a price direction")


MIDDLE_EAST = (r"\b(?:iran\w*|tehran|irgc|iraq\w*|israel\w*|gaza|hamas|hezbollah|houthis?|yemen\w*|saudis?|aramco|abqaiq|qatar\w*|"
               r"kuwait\w*|emirates|uae|bahrain|oman|syria\w*|lebanon|lebanese|hormuz|persian gulf|gulf (?:of oman|of aden|states?|"
               r"war|crisis|tensions?|allies|shipping|tankers?)|middle east|mideast|red sea|suez|mandeb)\b")

FACTORS = {f.name: f for f in (
    Factor(
        name="mideast_war_escalation",
        title="Middle East war escalation",
        family="supply",
        about=(MIDDLE_EAST,),
        never=r"\b(?:world cup|cricket|football|soccer|fifa|olympics?|grand prix|formula|tennis|golf|recipes?|airways|gulf of mexico|"
              r"gulf coast|iran contra|film|movie|eurovision)\b",
        premises=(
            "Missile and air strikes escalate the war in the Middle East",
            "Iran threatens to close the Strait of Hormuz as conflict in the Gulf escalates",
            "Drone attack on Saudi oil facilities and tankers in the Red Sea disrupts energy supplies",
        ),
        rewordings=(
            ("Fighting in the Middle East widens after new bombing raids and rocket fire",
             "Tehran warns it could block oil shipping through Hormuz as Gulf tensions rise",
             "Houthi attacks on oil tankers and Gulf oil infrastructure hit crude exports"),
            ("Military escalation between Iran and Israel raises fears of a regional war",
             "Naval confrontation in the Persian Gulf endangers the Strait of Hormuz",
             "Refineries, pipelines and ships carrying oil come under attack in the Gulf region"),
        ),
        easing=(
            "Ceasefire holds as fighting in the Middle East stops",
            "Iran agrees a deal and tensions in the Gulf ease",
            "Ships and oil exports move safely again through the Red Sea and the Strait of Hormuz",
        ),
    ),
)}
