Buttons start an action. Use `primary` for the main action on a screen, `secondary` for others, `ghost` for quiet actions in dense lists, and `danger` only for Escalate.

## Props
- `variant`: `primary` | `secondary` (default) | `ghost` | `danger`
- `size`: `sm` (32px, dense tables) | `md` (40px, default) | `lg` (48px, tablets and Escalate)
- `icon`: an `Icon` name shown before the label
- `iconOnly`: square icon button; `children` must be a string, used as its accessible label
- Any native button attribute (`onClick`, `disabled`, `type`)

## Do
- Label with a verb that says what happens: "Start patrol", "Mark as read out".
- Use one `primary` per panel or screen.
- Use `size="lg"` for everything on the Checkpoint App and for Escalate.

## Don't
- Don't use `danger` for Dismiss or Delete. It means "this goes to people outside the control room".
- Don't put two buttons with the same label side by side.
