---
name: arabic-ad-poster-studio
description: Creates agency-grade Arabic & English commercial ad posters and social media banners (square 1080x1080, portrait 1080x1350, story 1080x1920, banner 1920x1080) from a clean JSON spec. Combines photorealistic AI-generated or real product visuals (with zero garbled AI text) and a 2x supersampled Arabic RTL typography engine (Cairo-Black & Tajawal-Black) with 5 layouts (hero_product, luxury_dark, flash_sale, split_promo, service_card), offer badges, price tags, feature pills, CTA buttons, and --all-sizes batch export. Use for product ads, restaurant/cafe promos, flash sales, and service marketing posters.
---

# Arabic Ad Poster Studio (`ad-studio`)

Builds razor-sharp Arabic & English advertising posters for Facebook, Instagram, WhatsApp Status, Snapchat, and Web by separating **photorealistic imagery** (generated cleanly with `image-generator` or supplied by the user — zero AI text) from **2x supersampled Arabic RTL typography & layout composition** (`engine/render.py`).

## Capabilities
- **5 Pro Ad Layouts (`layout`):**
  - `hero_product`: Centered studio product showcase with gradient scrims, headline, offer badge, price tag, and CTA pill.
  - `luxury_dark`: Premium dark editorial frame with corner gold brackets, eyebrow pill, refined pricing, and subtle glow.
  - `flash_sale`: High-energy discount layout with bold red/gold offer starburst badge, crossed-out old price vs giant new price, and urgent CTA.
  - `split_promo`: Editorial RTL split — headline, features, and CTA on the right; product showcase on the left.
  - `service_card`: Clean agency service poster (web dev, design, courses, clinics) with 3 crisp feature cards and strong CTA (no product photo required).
- **4 Social Sizes (`--size` or `--all-sizes`):**
  - `square` (`1080×1080`) — Facebook / Instagram Feed
  - `portrait` (`1080×1350`) — High-engagement IG / FB Post
  - `story` (`1080×1920`) — WhatsApp / IG / TikTok / Snapchat Story
  - `banner` (`1920×1080`) — Facebook Cover / YouTube / Web Hero

## Workflow
1. If creating a product ad, generate a clean text-free studio visual via `image-generator` (with negative space at top/bottom or left side) OR use the user's product photo.
2. Write the ad spec JSON following `reference/ad-format.md`.
3. Render single size or all 4 sizes at once:
   ```powershell
   python engine/render.py examples/yemeni-coffee-ad-ar.json --size square --pack
   python engine/render.py examples/yemeni-coffee-ad-ar.json --all-sizes --pack
   ```
4. Visually inspect the rendered PNG before handing over.
