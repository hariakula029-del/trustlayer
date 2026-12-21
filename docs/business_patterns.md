# Business patterns planted in the BrightCart data (answer key)

BrightCart's data is synthetic. To make the analysis meaningful, the generator
(`scripts/generate_data.py`, marked `PATTERN` in the code) simulates each
customer's behavior with the rules below. The warehouse and the analysis
must **rediscover** these patterns from the raw data alone.

This doubles as a validation test: because the true behavior is known,
we can check that the pipeline, the semantic layer and the AI analysts
recover the right answers. Real projects never have this luxury.

| # | Pattern | Rule in the simulation | Expected finding |
|---|---|---|---|
| 1 | TikTok customers are cheap to win but disloyal | Cost to win: TikTok $17 vs Google $46 and Meta $38. Chance of ordering again: TikTok 42% vs 64–76% for other channels. | TikTok has the lowest CAC **and** the lowest lifetime value |
| 2 | Late deliveries drive customers away | A late delivery cuts the chance of ordering again to 55% of normal. Late deliveries are more common in the holiday rush and on the marketplace. | Repeat rate after a late first order: about 36% vs 62% |
| 3 | Deep first-order discounts attract one-time buyers | 20% off on the first order permanently lowers the repeat chance to 75% of normal. | Repeat rate: about 46% for 20% off vs about 61% for no discount |
| 4 | Clothing quietly loses value | Clothing costs 55–72% of its price (others 35–60%) and is refunded about 2.5x more often (wrong sizes). | Clothing gross margin about 39% vs about 54%; refund rate about 18% vs about 7.5% |

Also simulated: steady growth, holiday peaks every November and December,
and support tickets caused by real events (late delivery, refund, damaged electronics).

**How to talk about it in an interview:** "The data is synthetic, so I built it
with realistic customer behavior and known ground truth. That let me prove my
pipeline finds the right answers, and measure exactly how often each AI analyst got them wrong."
