A labelled single-line input with a hint or an error. Used for booking references, short codes, notes and the supervisor PIN.

## Props
- `id` (required), `label` (required)
- `hint`: shown under the input while there's no error
- `error`: replaces the hint; says what went wrong and how to fix it
- `mono`: monospace text for IDs, coordinates and booking references
- Any native input attribute

## Do
- Write errors that tell the person what to enter: "Enter the booking reference only."
- Use `mono` for anything a person reads character by character.

## Don't
- Don't ask for names, phone numbers or emails anywhere. The product holds no personal data.
