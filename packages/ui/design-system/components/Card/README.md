The basic container for content on the dashboard. A title, optional actions on the right, and a body. Can show a loading skeleton.

## Props
- `title`, `actions`, `children`
- `span`: width inside a `DashboardGrid`
- `loading`: shows a skeleton instead of the content; `loadingHeight` for maps, video and charts
- `flush`: no padding, for lists and tables

## Do
- Give every card a short title in sentence case.
- Use `loading` while data arrives, so the layout doesn't jump.

## Don't
- Don't put cards inside cards.
