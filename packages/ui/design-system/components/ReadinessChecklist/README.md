The pre-trek readiness check. Each item is Ready, Check or Blocks start. Any blocking item stops the trek from starting.

## Props
- `items`: `{ label, state: 'ok' | 'warn' | 'fail', detail? }[]`

## Do
- Give the detail that lets the operator fix it: "+94 s against GPS time".

## Don't
- Don't let a trek start with a failing item; the app disables Start trek.
