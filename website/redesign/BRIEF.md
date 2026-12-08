# Trekker Tracker website: redesign brief

## Why we're redesigning

Feedback so far, in the user's words: "looks fake", "pathetic", "no concept", "all so bad". What went wrong each time:

1. **Drawn things standing in for real things.** CSS and SVG "drones", flat map layers, floating rectangles. People can tell at once.
2. **A technique without an idea.** An "exploded view" of map layers explodes nothing anyone cares about. A technique has to serve a moment in the story.
3. **Stock photos doing all the work.** Generic photos in clever frames still read as a template.
4. **Too many effects at once.** Premium sites do one big thing per screen and keep the rest quiet.

## Who it's for, and what they must feel

| Visitor | They arrive asking | They should leave feeling |
|---|---|---|
| Trek operator | "Will this make my treks safer, and make me look good?" | "This is serious, modern, and made for trails like mine." |
| Forest / tourism department | "Is this credible enough to back?" | "They understand the mountains, and they respect privacy." |
| Investor, press, partner | "Is this a real company with a real idea?" | "Ambitious, clear, beautifully executed." |

Most visitors in India arrive **on a phone, often on 4G**. Everything must look best on a phone first and load fast.

## What the site must say (unchanged, aspirational, no internals)

Every trekker, home safe. → The mountains don't send warnings. → Our mission: every trail watched over. → The whole trail at a glance / eyes in the sky / no one slips through / help moving before anyone calls. → We count people, never who. → Who we work with. → Partner with us.

## Design principles for every option

1. **Real material only.** Real footage, real photographs, real depth. No drawn drones, no clip-art.
2. **One idea per screen.** One big moment, then calm.
3. **Motion that means something.** Every movement says "watching over", "rising above" or "finding the one behind".
4. **Type does the heavy lifting.** Big, confident headlines; few words.
5. **Restraint in colour.** Mostly photo and black or paper. Amber only for "the one who needs help". Mint for "safe" or "seen".
6. **Phone first.** Every effect has a phone version that works with touch and tilt, not just a mouse.
7. **Fast.** Hero visible in under 2 seconds on 4G; no heavy libraries.

## Three directions (each a different emotion)

### A · "Ascent": a scroll-driven aerial film
Scrolling *is* the drone rising. Real aerial footage over trekkers plays forward and backward with the scroll, like Apple's product pages. The film carries the story; words arrive at set points. Feels: cinematic, awe, "we see what you can't".

### B · "Living photographs": real 3D from real photos
Each photograph gets a depth map (computed with an open-licence AI model), so it moves in true 3D as you scroll, move the mouse or tilt the phone: near ridges move more than far peaks. The headline sits *behind* the mountain. Feels: wonder, calm, premium, a nature documentary.

### C · "Field journal": editorial and human
A light, magazine-quality layout: large serif headlines, documentary photography in a confident asymmetric grid, small hand-placed captions, numbered chapters, slow reveals. The least "techy". Feels: trust, warmth, credibility, like Patagonia or a National Geographic feature.

## How we judge them
- Does the first screen alone make you want to keep scrolling?
- Would a forest department officer trust it?
- Does it look as good on a ₹15,000 Android phone as on a laptop?
- Does anything look fake?
