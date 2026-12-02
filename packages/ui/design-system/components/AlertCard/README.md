One alert with its evidence and the four operator actions: Acknowledge, Dismiss, Re-inspect and Escalate. Escalate is the only way an incident is created.

## Props
- `alert`: `{ id, title, rule, zone, severity, confidence, ageMin, coords?, context?, status }`
- `evidence`: the evidence frame or clip element (placeholder if omitted)
- `threshold`: site alert threshold for the confidence meter
- `onAcknowledge`, `onDismiss`, `onReinspect`, `onEscalate`

## Do
- Title the alert with what was seen: "Possible lost or injured trekker".
- Give context from expected presence: "Group G-12 expected nearby."
- Ask for a reason when Dismiss is pressed (false positive, legitimate, duplicate, other).

## Don't
- Don't auto-dismiss alerts or hide them after a time.
- Don't move Escalate next to Dismiss.
