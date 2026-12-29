# Children's Coloring Storybook Studio (`coloring-story-studio`)

A production-grade, offline-first children's coloring storybook publishing pipeline integrated into the `allSkill` / `arabic-reels-studio` ecosystem.

---

## 1. Architecture Overview

`coloring-story-studio` reuses existing `allskill_core` infrastructure (`arabic.py`, `fonts.py`, `io.py`, `errors.py`, `quality.py`, `visual_bible.py`, `schema_validation.py`, `preflight.py`, `providers/`, `service.py`, `jobs.py`) and adds zero mandatory external dependencies.

```
coloring-story-studio/
├── SKILL.md                        # Skill manifest & quickstart
├── README.md                       # Technical & usage documentation
├── brand.json                      # White-label defaults
├── engine/
│   ├── models.py                   # Typed domain dataclasses & validation
│   ├── character_bible.py          # Character Bible + VisualBible / kids-stories bridge
│   ├── story_engine.py             # 12 categories, 3 age groups, 8-stage narrative arc
│   ├── storyboard_engine.py        # Page-by-page composition planner & prompt builder
│   ├── activities.py               # 10 optional printable B&W educational activities
│   ├── coloring_lineart.py         # Offline 2x-supersampled pure B&W line-art synthesizer
│   ├── image_pipeline.py           # Provider abstraction (local-lineart, mock, runway, openai-image)
│   ├── illustration_validator.py   # Coloring QC metrics + heuristic ref check + manual review queue
│   ├── layout_engine.py            # 5 page formats, 9 page templates, RTL/LTR typography
│   ├── pdf_exporter.py             # Pure-Python PDF 1.4 writer (embedded TTF CIDFontType2 vector text)
│   ├── project_manager.py          # 13-step workflow, checkpointing, resume, single-page regen
│   └── cli.py                      # Standalone & `allskill.py coloring-book` CLI
├── examples/
│   ├── arnoub-forest-adventure-ar.json
│   └── maya-starlight-garden-en.json
└── tests/
    └── test_coloring_story_studio.py
```

---

## 2. Dependencies

No new mandatory dependencies are introduced. Everything runs on the existing `requirements.txt` environment:

- `Pillow>=9.5` (line-art rendering, PNG page export, image QC)
- `numpy>=1.24` (pixel-level pure-white, color-contamination, gray-shading, ink-density QC)
- `arabic-reshaper>=3.0` and `python-bidi>=0.4` (Arabic RTL shaping & BiDi ordering)
- `jsonschema>=4.18` (Draft 2020-12 spec validation)
- Central SIL OFL TrueType fonts (`assets/fonts/Tajawal-*.ttf`, `assets/fonts/Cairo-Black.ttf`) embedded natively as CIDFontType2 vector fonts inside exported PDFs.

Optional paid image providers use existing environment variables (never invoked without explicit `--allow-paid` / `allow_paid_providers: true` and budget limits):
- `RUNWAYML_API_SECRET` (via `allskill_core.providers.runway.RunwayProvider`)
- `OPENAI_API_KEY` (via explicit `openai-image` adapter)

---

## 3. 13-Step Production Workflow (CLI)

### Quick End-to-End Build (Offline Default)
```powershell
python allskill.py coloring-book build coloring-story-studio/examples/arnoub-forest-adventure-ar.json
python allskill.py coloring-book build coloring-story-studio/examples/maya-starlight-garden-en.json
```

### Step-by-Step Controlled Workflow
```powershell
# Steps 1–2: Create & configure project
python allskill.py coloring-book create --project-dir out/my-book --spec coloring-story-studio/examples/arnoub-forest-adventure-ar.json

# Steps 3–4: Generate, edit, and approve story
python allskill.py coloring-book generate-story out/my-book
python allskill.py coloring-book edit-story out/my-book --page 2 --text "نص محدّث للصفحة الثانية."
python allskill.py coloring-book approve-story out/my-book

# Steps 5–6: Generate, inspect, and approve Character Bible reference sheets
python allskill.py coloring-book generate-characters out/my-book
python allskill.py coloring-book approve-characters out/my-book

# Steps 7–8: Generate and approve page-by-page Storyboard
python allskill.py coloring-book generate-storyboard out/my-book
python allskill.py coloring-book approve-storyboard out/my-book

# Check cost estimate before generation
python allskill.py coloring-book estimate-cost out/my-book

# Steps 9–10: Generate illustrations page-by-page, review, or regenerate one page
python allskill.py coloring-book generate-illustrations out/my-book
python allskill.py coloring-book regenerate-page out/my-book --page 4 --composition low_angle_hero
python allskill.py coloring-book review-page out/my-book --page 4 --status approved --notes "Clean outlines"

# Resume after any interruption (skips completed valid pages)
python allskill.py coloring-book resume out/my-book

# Steps 11–13: Assemble, preview, and export (PDF + PNGs + ZIP + JSON + TXT/MD)
python allskill.py coloring-book assemble out/my-book
python allskill.py coloring-book preview out/my-book
python allskill.py coloring-book export out/my-book
```

### Validation & Preflight
```powershell
python allskill.py skill-check coloring-story-studio coloring-story-studio/examples/arnoub-forest-adventure-ar.json
python allskill.py preflight coloring-story-studio/examples/arnoub-forest-adventure-ar.json --skill coloring-story-studio
```

---

## 4. Provider & Quality Guarantees

- **Offline-First Safety:** Core storytelling, character locking, storyboarding, activities, line-art rendering, layout, and vector-text PDF export work 100% offline at `$0.00`.
- **No Silent Paid Switching:** `ColoringImagePipeline` raises `ProviderConfigurationError` if a paid provider is requested without `allow_paid_providers=True`, or if an offline primary attempts to fall back to a paid provider.
- **Honest Validation:** `validate_coloring_illustration()` deterministically verifies dimensions, pure-white background, zero color contamination, zero gray shading/gradients, and absence of heavy black fills, while explicitly flagging reference-consistency checks as heuristic and preserving a manual visual review queue.
- **Vector PDF Typography:** Text in exported PDFs is encoded via embedded TrueType `CIDFontType2` + `ToUnicode` CMap streams (never rasterized), cleanly separated from lossless `FlateDecode` printable artwork XObjects.

---

## 5. Running Automated Tests
```powershell
pytest coloring-story-studio/tests/test_coloring_story_studio.py -v
```
