# Output Schema

The exporter writes a single workbook with one sheet, `Models`, where each
row is one motorcycle and every field is its own column.

## Column order

```
url, name, category, sub_category, model_year, price, description,
spec_<a>, spec_<b>, …            (sorted alphabetically, union across all records)
feature_1, feature_2, …, feature_N    (N = max features seen on any page)
image_1, image_2, …, image_M          (M = max images seen on any page)
```

## Meta columns

| Column         | Source (in priority order)                                                | Example                                            |
| -------------- | ------------------------------------------------------------------------- | -------------------------------------------------- |
| `url`          | The page URL the row was scraped from.                                    | `https://www.ktm.com/en-gb/travel/1390-super-adventure-s.html` |
| `name`         | JSON-LD `name` → `og:title` → `<h1>`                                      | `1390 SUPER ADVENTURE S 2025`                      |
| `category`     | Breadcrumb (penultimate crumb) → JSON-LD `category` → first URL segment.  | `Travel`                                           |
| `sub_category` | Last breadcrumb crumb when the breadcrumb has ≥ 2 entries.                | `1390 Super Adventure S`                           |
| `model_year`   | First `20\d\d` substring found in `name`.                                 | `2025`                                             |
| `price`        | JSON-LD `offers.price` (+ currency) → first `£N,NNN.NN` match in body.    | `19499 GBP` or `£19,499`                           |
| `description`  | JSON-LD `description` → `og:description` → `<meta name=description>`.     | `The Beast.`                                       |

When a strategy fails the parser falls through to the next; if none match,
the cell is empty.

## `spec_*` columns

One column per distinct spec key seen across **all** scraped records. Keys
are normalised to snake_case so case/whitespace variants merge (`Engine Type`,
`engine type`, `engine-type` all become `spec_engine_type`).

Sources tried in order:

1. `<table>` rows: first `<th>`/`<td>` is the key, second is the value.
2. `<dl>` lists: paired `<dt>`/`<dd>`.
3. Two-column rows under any element with `class*="spec"`, `class*="tech"`, or `class*="datasheet"` — left child = label, right child = value.

The first source to set a key wins; later strategies don't overwrite.

A row that doesn't have a given key gets a blank cell. Example schema after
unioning a Naked Bike (has `spec_dry_weight`) and a Motocross (has `spec_bore`):

| name             | spec_bore | spec_displacement | spec_dry_weight |
| ---------------- | --------- | ----------------- | --------------- |
| 1390 Super Duke R |          | 1350 cc            | 200 kg           |
| 450 SX-F          | 95 mm     | 449.9 cc           |                  |

## `feature_*` columns

Numbered `feature_1` through `feature_N`, where `N` is the longest feature
list found on any model page. Bullets shorter than the max get blank cells
in the trailing positions.

Sources, in order:

1. `<li>` items inside any container whose class matches `highlight`, `feature`, `usp`, or `benefit`.
2. Card-style blocks: heading + paragraph inside `class*="feature"`/`class*="card"` — emitted as `"Heading: body"`.

Bullets shorter than 3 chars or longer than ~400–600 chars are skipped. Cards
have a slightly higher cap because the body text is included.

## `image_*` columns

Numbered `image_1` through `image_M`. Every URL is **absolute** —
relative paths are resolved against the model's page URL via `urljoin`.

Sources, in DOM order:

1. JSON-LD `image` (string or array)
2. `og:image`
3. `<img>` `src`, `data-src`, `data-lazy-src`, `data-original`
4. `<img>` and `<source>` `srcset` / `data-srcset` (every candidate, not just the highest-res)
5. Inline `style="background-image: url(...)"`

Each URL is added once. URLs without an obvious image extension
(`.jpg/.jpeg/.png/.webp/.avif`) are skipped, so tracking pixels and SVG
sprites don't pollute the columns.

## Empty cells

Empty values are written as blank strings, not `None` or `"N/A"`. Filter or
sort works correctly in Excel — empty cells stay at the bottom of an
ascending sort.

## Header row

- Row 1 is bold white-on-dark, wrapped, and frozen so the header stays
  visible while scrolling.
- Column widths auto-size up to 60 chars; longer values (most image URLs)
  still fit in the cell, just clipped visually until you widen the column.
