Starts an action. `primary` for the main action, `secondary` for others, `ghost` for quiet actions, `danger` only for Escalate. Shows a spinner while the action runs.

## Props
- `variant`: `primary` | `secondary` (default) | `ghost` | `danger`
- `size`: `md` (default, 40px) | `sm` (32px, desktop tables only). On touch screens every button is at least 44px.
- `icon`, `iconOnly` (children becomes the accessible name), `loading`, `block` (full width)

## Do
- Start the label with a verb: "Start patrol", "Look again".
- Use one `primary` button per card.

## Don't
- Don't use `danger` for Dismiss or Delete. Red means "this calls people in".
