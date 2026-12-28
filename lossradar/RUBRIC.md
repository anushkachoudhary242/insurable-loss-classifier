# Labelling Rubric — Insurable Loss Event Detection

## Objective
Flag a news item **YES** when it describes a **specific event that has already occurred (or is actively occurring) and that has caused, or by its nature directly entails, an insured loss** — physical damage to property or assets, bodily injury or death, or a direct covered-peril loss (cyber business interruption and marine/aviation casualty included). Everything else is **NO**. The output feeds near-real-time monitoring, so under genuine ambiguity favour recall.

## YES — all three must hold
1. **An event, not a possibility.** It has happened or is happening now: past/present tense, emergency services on scene, "assessments under way".
2. **A loss-causing peril.** Fire, explosion, storm, flood, hail, earthquake, landslide, drought; structural or infrastructure failure; industrial accident; transport crash, derailment or grounding; or a cyber attack.
3. **Loss is present or unavoidable.** Property damaged or destroyed, people hurt or killed, operations halted — or the peril is of a kind that inherently generates claims (ship grounding, M6+ quake near a populated coast) even before the damage tally.

## NO
- **Forecasts, warnings, outlooks, advisories, threats** — red-flag warnings, "forecast to strengthen", seasonal outlooks, a tropical depression not yet landfalling, a strike ballot.
- **Insurance / financial market news** — share moves, downgrades, funding rounds, renewal pricing, premium forecasts, capital withdrawal, insolvency/administration. NO even when the subject is an insurer or a peril.
- **Research, studies, academic papers, new methods.**
- **Regulation, consultations, policy or corporate-strategy announcements, sport, opinion.**
- **Litigation over historical events** — a court award quantifies an old loss; it is not a new loss event.
- **Routine or planned operational events** — flaring "described as routine", planned maintenance or software upgrades that overrun, IT outages with no physical cause, minor weather closures with "no incidents reported".
- **Precautionary action with no confirmed damage** — pipeline shut on a sensor anomaly with no leak, precautionary aircraft landing with no injury or damage, evacuation where the structure has not failed.

## Edge cases
| Situation | Rule |
|---|---|
| Peril occurred, damage not yet confirmed (earthquake, offshore grounding) | **YES / LOW** if losses are plausible and assessment is under way. |
| Preliminary, unverified or single-source report of a damaging event | Classify on the event described → **YES / LOW**. Do not downgrade to NO just for being early. |
| Cyber | **YES** only with actual operational disruption, data loss causing harm, or ransom impact. Mere exposure "with no misuse detected", or premium commentary → **NO**. |
| Business interruption with no physical peril | **NO** unless caused by a covered peril or a cyber attack. |
| Bodily injury with no property damage | **YES** (casualty / employers' liability). |
| Slow-onset perils (drought, subsidence) | **YES / LOW** once concrete losses appear (crop damage, usage restrictions); **NO** while only developing. |
| Minor marine or aviation casualty (breakdown, tow, warning light) | **YES / LOW** — salvage or machinery claim likely — unless purely precautionary with no damage. |
| Precautionary evacuation alongside a confirmed damaging event | Still **YES** — the evacuation does not dilute the loss. |

## Confidence
- **HIGH** — event clearly occurred, loss explicitly stated or unavoidable, reporting not flagged as unverified or single-source, insurability of the peril not in doubt.
- **LOW** — any of: damage pending assessment; peril only; "preliminary" / "unverified" / "local media" / single eyewitness; borderline insurability (slow-onset, pure liability, minor breakdown, harmless data exposure); or the YES/NO call is itself finely balanced.

## Decision rule
1. Forecast, warning, outlook, or future/threatened action? → **NO**.
2. Market / financial / insurance-industry, research, regulation, litigation on past events, opinion, sport, corporate strategy, insolvency? → **NO**.
3. Explicitly routine or planned, or a non-physical disruption with no covered peril? → **NO**.
4. Precautionary shutdown or evacuation with no loss-causing event and no confirmed damage? → **NO / LOW**.
5. Otherwise — a real event **+** a loss-causing peril **+** loss present or inherent? → **YES** (HIGH if damage confirmed and reporting solid, otherwise LOW).
6. Still balanced? Default **YES / LOW**: a missed loss event costs more than a false alert in a monitoring feed. This tie-break never overrides steps 1–2.
