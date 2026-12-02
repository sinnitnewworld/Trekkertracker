A small label with a colour, an icon and a word. `StatusBadge` is built on it. Use `Badge` directly for things that are not zone statuses, like alert severity or "Acknowledged".

## Props
- `tone`: `ok` | `warning` | `alert` | `neutral` | `brand`
- `icon`, `solid`, `children`

## Do
- Keep the word to one or two.

## Don't
- Don't use `solid` on more than one badge per card.
