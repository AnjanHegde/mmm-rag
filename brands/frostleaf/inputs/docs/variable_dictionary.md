# Variable dictionary: Frostleaf MMM (frostleaf_v1)

All variables are weekly and by market (Northeast, South, West). Weeks start on Monday.

## Dependent variable
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| sales | Sales value | USD thousand per week | Retail sell-out | None |

## Media variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| spend_tv | TV media spend | USD thousand per week | Media agency invoices | Adstock θ=0.5, Hill shape 2.0 |
| spend_youtube | YouTube media spend | USD thousand per week | Media agency invoices | Adstock θ=0.3, Hill shape 1.0 |
| spend_meta | Meta media spend | USD thousand per week | Media agency invoices | Adstock θ=0.2, Hill shape 1.0 |
| spend_search | Search media spend | USD thousand per week | Media agency invoices | Adstock θ=0.0, Hill shape 1.0 |
| spend_influencer | Influencer media spend | USD thousand per week | Media agency invoices | Adstock θ=0.2, Hill shape 1.5 |
| spend_retail_media | Retail media media spend | USD thousand per week | Media agency invoices | Adstock θ=0.1, Hill shape 1.0 |

## Control variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| price_index | Average shelf price relative to the start of the period | Index, 1.0 = reference | Retail audit | Linear, elasticity -1.4 |
| distribution_nd | Numeric distribution: share of stores stocking the brand | % of stores | Retail audit | Linear above 58.0% |
| competitor_promo | Whether a main competitor ran a price promotion that week | 1 = yes, 0 = no | Competitive tracking | Fixed effect of -5.0% of base |

## Derived terms
| Term | Definition |
|---|---|
| base | Sales with no media and controls at reference levels |
| seasonality | Yearly cosine cycle with amplitude 25.0% of base |
| residual | Actual sales minus all modelled drivers |

## Channel labels
| Code | Label | Flighting pattern |
|---|---|---|
| tv | TV | flighted |
| youtube | YouTube | always on |
| meta | Meta | always on |
| search | Search | always on |
| influencer | Influencer | sporadic |
| retail_media | Retail media | always on |
