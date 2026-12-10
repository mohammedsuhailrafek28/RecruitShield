# EMSCAD audit

Dataset SHA-256: `59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60`  
Rows: 17880

## Class balance

```json
{
  "fraudulent": 866,
  "legitimate": 17014,
  "positive_rate": 0.0484
}
```

## Duplicates

```json
{
  "exact_duplicate_rows_combined_text": 2888,
  "exact_duplicate_groups": 757,
  "exact_groups_with_conflicting_labels": 0,
  "near_duplicate_description_pairs_jaccard_ge_0_8": 123262,
  "near_duplicate_pairs_with_conflicting_labels": 46,
  "empty_description_rows": 1
}
```

## Missingness by class

| field | fraudulent | legitimate |
|---|---|---|
| title | 0.0 | 0.0 |
| company_profile | 0.6778 | 0.1599 |
| description | 0.0 | 0.0 |
| requirements | 0.1767 | 0.1493 |
| benefits | 0.4192 | 0.4022 |
| salary_range | 0.7425 | 0.8445 |
| department | 0.6132 | 0.6475 |

## Label-quality notes

- Labels are the dataset authors' manual annotations; no independent re-annotation was performed here.
- Conflicting labels among exact/near duplicates indicate label noise or template reuse and are reported above.
- Strong missingness asymmetries (e.g. company_profile, has_company_logo) are shortcut features that may not transfer to other platforms.
- Postings date from 2012-2014 and are predominantly US-based; transfer to Indian recruitment is untested.
