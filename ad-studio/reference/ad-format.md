# Ad Poster JSON Format (`engine/render.py`)

```json
{
  "lang": "ar",
  "font": "cairo",
  "layout": "luxury_dark | hero_product | flash_sale | split_promo | service_card",
  "theme": "dark_gold | emerald | crimson | paper | navy",
  "image": "assets/coffee-hero.png",
  "eyebrow": "إصدار محدود • محمصة مختصة",
  "headline": ["مذاق ^البن اليمني^", "بأعلى جودة"],
  "subheadline": "محمّص طازجاً يومياً من أجود مزارع حراز",
  "badge": "خصم 25%",
  "price": "45 ريال",
  "old_price": "60 ريال",
  "features": [
    "حبوب أرابيكا 100% طبيعية",
    "توصيل سريع في نفس اليوم",
    "تغليف محكم لحفظ النكهة"
  ],
  "cta": "اطلب الآن",
  "contact": "للطلب عبر الرسائل المباشرة",
  "brand_name": "Abdulkhaliq Ali Al-Saidi"
}
```

## Colored Word Tokens (in `headline` and `subheadline`)
- `*red*`, `^gold^`, `_green_`, `~cyan~`

## CLI Usage
```powershell
python engine/render.py examples/yemeni-coffee-ad-ar.json --size square --pack
python engine/render.py examples/yemeni-coffee-ad-ar.json --all-sizes --pack
```
