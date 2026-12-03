One alert with its drone photo and the four things an operator can do: Acknowledge, Look again (send the drone back), Dismiss, and Escalate. Escalate is the only way to call the ground team. On phones the buttons stack and Escalate sits apart at the bottom.

## Props
- `alert`: `{ id, title, rule, zone, severity, confidence?, ageMin, coords?, context?, status }`. Leave `confidence` out for alerts from GPS or scans; the AI confidence bar only shows when it is set.
- `evidence`: the drone photo or clip. Leave it out for alerts from GPS or scans: the card then shows text only, with no empty photo box.
- `threshold`: the site's alert threshold
- `onAcknowledge`, `onReinspect`, `onDismiss`, `onEscalate`

## Do
- Title the alert with what was seen: "Possible lost or injured trekker".
- Add context from what was expected: "Group G-12 is expected nearby."
- Ask for a reason when someone dismisses an alert.

## Don't
- Don't close alerts automatically.

## Labels and API actions
Acknowledge = `ack`, Look again = `reinspect`, Dismiss = `dismiss`, Escalate = `escalate` (App API §2.10).

- Action buttons appear only for the handlers you pass. A card with no handlers is read-only (for example in a summary list), so it never shows buttons that do nothing.
