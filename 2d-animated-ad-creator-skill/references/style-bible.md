# Style bible

Choose ONE system per ad. Repeat its **style line** word for word at the top of every prompt.

## A. Flat Vector (clean, fast, modern)
**Style line:**
`2D flat vector animation style, clean uniform outlines, bold flat colours, minimal soft shading, simple geometric shapes, readable silhouettes, plain uncluttered backgrounds, no gradients on skin, no texture, no photorealism, no 3D render`
- **Palette:** 5-6 colours max (1 brand colour, 2 neutrals, 1 accent, skin tones).
- **Lighting:** flat; use a single cast shadow under characters only.
- **Faces:** big readable eyes, simple mouths. Exaggerate expressions.
- **Works best for:** apps, gadgets, services, quick humour.

## B. Painted Storybook (warm, emotional)
**Style line:**
`2D hand-painted storybook illustration, soft gouache texture, visible paper grain, gentle brush edges, warm natural light, muted harmonious palette, expressive faces, no vector fill, no hard outlines, no photorealism, no 3D render`
- **Palette:** warm muted tones. Choose 1 signature colour for the product.
- **Lighting:** soft directional light (window light, golden hour). Mood shifts with the story.
- **Works best for:** wellness, family, food, emotional brand stories.

## Character sheet prompt (one per character)
```
[STYLE LINE]
Character reference sheet of [NAME]: [identity sentence: age, body shape, face shape, hair style + colour, eye colour, outfit with exact colours, one signature accessory].
Seven panels on a plain light background, arranged in two rows:
front view, three-quarter view, side profile, back view, happy close-up, frustrated close-up, surprised close-up.
Same proportions, same line weight and same colours in every panel. 16:9 sheet. No text, no logos.
```
- **Identity sentence:** write it once and paste it unchanged into every scene prompt.
- **Child or older version:** a new sheet with its own identity sentence.

## Product sheet prompt
```
[STYLE LINE]
Product reference sheet of [PRODUCT NAME]: [exact shape, size relative to a hand, main colour, cap/buttons/screen details, label text "[EXACT LABEL TEXT]" in [font style]].
Views: front, three-quarter, back, in a hand for scale, close-up of the label. Same illustrated world as the characters. Plain background. Label text must be readable and spelled exactly.
```
**Product lock:** in every scene where the product appears, add: `the [PRODUCT NAME] exactly as in the product sheet, same shape, colour and label`.

## Environment sheet (optional)
```
[STYLE LINE]
Environment reference: [location], [time of day], [3-4 key props], simple readable layout, no people, 9:16.
```
