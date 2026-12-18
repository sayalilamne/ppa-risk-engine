# Color palette

The dashboard uses one palette that runs from crimson through coral and peach to blue. It is built on the red-to-blue diverging scale (ColorBrewer RdBu, 11 classes) with the site's coral accent added. Warm colors mean cost, money flowing out and solar. Cool colors mean hedged, fixed-price positions and wind. Coral is kept for *your* portfolio and for highlighted result numbers.

![Palette swatches](color_palette.svg)

All colors are defined as CSS custom properties in [web/css/app.css](../web/css/app.css). The two chart ramps are in [web/js/charts.js](../web/js/charts.js).

## Warm: crimson, coral, peach, yellow

| Swatch name | Hex | Used for | Contrast on white |
|---|---|---|---|
| Dark crimson | `#67001f` | End of the diverging scale (reference) | 13.2:1 |
| Crimson | `#b2182b` | Solar (strategy B, solar VPPA); highest prices on the heatmap | 6.9:1 |
| Coral ink | `#b8452f` | Result numbers: headline number tiles and highlighted numbers in text; recommendation label; cost increases | 5.3:1 |
| Coral | `#db634c` | **Accent:** your portfolio, focus outline | 3.6:1 (graphics only) |
| Heat coral | `#d6604d` | High prices on the heatmap | 3.7:1 (graphics only) |
| Peach | `#f4a582` | Floating market purchases (fixed vs floating, grid cost bar, mix bar) | 2.0:1 (fills only) |
| Light peach | `#fddbc7` | Moderate prices on the heatmap | 1.3:1 (fills only) |
| Butter yellow | `#e0ac2c` | **Reserved, not used.** Tried for solar and replaced by crimson. Keep for a future category that must stand apart from both reds and blues | 2.1:1 (fills only) |

## Middle

| Swatch name | Hex | Used for |
|---|---|---|
| Near white | `#f7f7f7` | The $0/MWh midpoint of the heatmap |

## Cool: blue to navy

| Swatch name | Hex | Used for | Contrast on white |
|---|---|---|---|
| Blue wash | `#eaf3f9` | Highlighted table row background | (background) |
| Pale blue | `#d1e5f0` | Slider track, low end of the blue ramp | 1.3:1 (fills only) |
| Light blue | `#92c5de` | Negative prices on the heatmap, blue ramp | 1.9:1 (fills only) |
| Mid blue | `#4393c3` | Wind (strategy C, wind VPPA) | 3.4:1 (graphics only) |
| Strong blue | `#2166ac` | Block swap and strategy D, fixed price, sliders, "live engine" dot, price duration line, savings | 5.9:1 |
| Navy | `#053061` | Strategy D24, net cost bar, deepest negative prices | 13.1:1 |

## Neutrals

| Name | Hex | Used for |
|---|---|---|
| Ink | `#111111` | Headings, bold text, chart titles |
| Body | `#333333` | Descriptive body text (light Raleway) |
| Result text | `#5c5c5c` | Text that reports results (Inter regular), so coral numbers stand out |
| Muted | `#6b6b6b` | Chart notes, axis labels, captions, the page name above each page title |
| Warm gray | `#8b857d` | Strategy A (market only), chart baselines |
| Border | `#e4e1dd` | Section boxes, control dividers |
| Hairline | `#eeeae5` | Chart gridlines |

## Strategy colors at a glance

| Strategy | Color | Hex |
|---|---|---|
| A. Business as usual (market only) | Warm gray | `#8b857d` |
| B. Fixed-price solar | Crimson | `#b2182b` |
| C. Diversified (wind) | Mid blue | `#4393c3` |
| D. Risk-optimized (block swap) | Strong blue | `#2166ac` |
| D24. Risk-optimized 24/7 | Navy | `#053061` |
| Your portfolio | Coral | `#db634c` |
| Floating market share | Peach | `#f4a582` |

## Chart ramps

- **Diverging (price heatmap), centred on $0/MWh:** `#053061` → `#2166ac` → `#92c5de` → `#f7f7f7` → `#fddbc7` → `#f4a582` → `#d6604d` → `#b2182b`. Blue is below zero, white is zero and red is the highest prices.
- **Sequential (hourly clean-energy match):** `#f7f7f7` → `#d1e5f0` → `#92c5de` → `#4393c3` → `#2166ac` → `#053061`.

## Rules

- Text needs at least 4.5:1 contrast on white. For small text use crimson, coral ink, strong blue, navy or the neutrals. Coral, mid blue, peach and the light shades are for fills, lines and large marks only.
- Coral means "yours" or "a result". Don't use it for any other category.
- Crimson (solar) and coral (your portfolio) are both reds. Keep the portfolio line thicker with markers so they read apart.
- When a caption names a color ("blue dots", "blue cells"), update it whenever the palette changes.
