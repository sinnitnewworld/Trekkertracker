Shows how confident the AI is in a detection, as a bar with the number beside it. The red tick marks the site's alert threshold.

## Props
- `value`: 0–1
- `threshold`: 0–1, optional
- `label`: defaults to "Confidence"

## Do
- Always show it on alerts that come from video.

## Don't
- Don't colour the bar by confidence. A 90% detection is not "safer" than a 60% one.
