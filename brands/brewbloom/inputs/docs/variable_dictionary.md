# Variable dictionary: Brewbloom MMM (brewbloom_v1)

All variables are weekly and by market (North, South, East, West). Weeks start on Monday.

## Dependent variable
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| sales | Sales value | INR lakh per week | Retail sell-out | None |

## Media variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| spend_tv | TV media spend | INR lakh per week | Media agency invoices | Adstock θ=0.6, Hill shape 2.0 |
| spend_youtube | YouTube media spend | INR lakh per week | Media agency invoices | Adstock θ=0.3, Hill shape 1.0 |
| spend_meta | Meta media spend | INR lakh per week | Media agency invoices | Adstock θ=0.2, Hill shape 1.0 |
| spend_search | Search media spend | INR lakh per week | Media agency invoices | Adstock θ=0.0, Hill shape 1.0 |
| spend_print | Print media spend | INR lakh per week | Media agency invoices | Adstock θ=0.3, Hill shape 1.5 |
| spend_ooh | OOH media spend | INR lakh per week | Media agency invoices | Adstock θ=0.4, Hill shape 1.5 |

## Control variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| price_index | Average shelf price relative to the start of the period | Index, 1.0 = reference | Retail audit | Linear, elasticity -1.2 |
| distribution_nd | Numeric distribution: share of stores stocking the brand | % of stores | Retail audit | Linear above 70.0% |
| competitor_promo | Whether a main competitor ran a price promotion that week | 1 = yes, 0 = no | Competitive tracking | Fixed effect of -6.0% of base |

## Derived terms
| Term | Definition |
|---|---|
| base | Sales with no media and controls at reference levels |
| seasonality | Yearly cosine cycle with amplitude 12.0% of base |
| residual | Actual sales minus all modelled drivers |

## Channel labels
| Code | Label | Flighting pattern |
|---|---|---|
| tv | TV | flighted |
| youtube | YouTube | always on |
| meta | Meta | always on |
| search | Search | always on |
| print | Print | sporadic |
| ooh | OOH | flighted |
