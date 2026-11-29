# Draft email: Anthropic model serving costs more on Azure Databricks

This is a draft for the operator to send to the Databricks account team. It holds no account, workspace or warehouse IDs. Add them when sending if Databricks asks for them.

---

**Subject:** Why does Anthropic model serving list at $0.105 per DBU on Azure and $0.070 on AWS?

Hi,

We use Claude models through the Databricks AI Gateway on two Databricks accounts. One runs on AWS and one on Azure. Both bill the same product, `PREMIUM_ANTHROPIC_MODEL_SERVING`, but the Azure account lists it at 1.5 times the AWS price per DBU. We'd like to understand why, and whether we can change it.

## What we measured

We read `system.billing.usage` joined to `system.billing.list_prices` on each account, for 2026-11-23 to 2026-11-29. Both accounts run their model serving in a US East region.

| Account | Product | DBU | List price | USD per DBU |
|---|---|---|---|---|
| AWS | PREMIUM_ANTHROPIC_MODEL_SERVING | 43,610.10 | $3,052.71 | $0.070 |
| Azure | PREMIUM_ANTHROPIC_MODEL_SERVING | 2,407.90 | $252.83 | $0.105 |

Your public price page lists Claude Opus 5.5 at 57.143 DBU per million input tokens. At $0.070 per DBU that is $4 per million, the same as Anthropic's own price.

## How the bill compares with Anthropic's own prices

- **AWS:** The AI Gateway usage table gave the token counts for the week. At Anthropic's published prices, those tokens cost $2,775.45. The AWS bill is $3,052.71, which is 1.10 times that. We read this as the 10% uplift for regional processing on your price page.
- **Azure:** We ran a benchmark on 2026-11-29 from 05:00 to 09:59 UTC and compared the gateway's token counts with the bill hour by hour. The bill was 1.651 times Anthropic's price in every hour. That is the same 1.10 uplift on DBUs, times the $0.105 per DBU list price, which is 1.5 times the public rate.

So for the same tokens, AWS bills 1.10 times Anthropic's direct price, and Azure bills 1.65 times.

## Our questions

1. Why is the Azure list price for `PREMIUM_ANTHROPIC_MODEL_SERVING` $0.105 per DBU, when the public price page and our AWS account show $0.070?
2. Is the 10% DBU uplift the regional processing uplift? Can we use global processing instead, and how would we set that on an AI Gateway endpoint?
3. Do Claude Sonnet 5.5 and Claude Haiku 5.5 carry the same Azure price and uplift? We plan to run our next benchmark on those two models.
4. Can the Azure price be brought in line with AWS, through a contract change, a different SKU or a different region?
5. Does any discount or commitment apply to either account that the list price above doesn't show?

## The query we ran

```sql
SELECT u.sku_name,
       round(sum(u.usage_quantity), 2) AS dbu,
       round(sum(u.usage_quantity * p.pricing.effective_list.default), 2) AS list_usd,
       max(p.pricing.effective_list.default) AS usd_per_dbu
FROM system.billing.usage u
LEFT JOIN system.billing.list_prices p
  ON p.sku_name = u.sku_name AND p.cloud = u.cloud
 AND u.usage_start_time >= p.price_start_time
 AND (p.price_end_time IS NULL OR u.usage_start_time < p.price_end_time)
WHERE u.usage_date BETWEEN DATE'2026-11-23' AND DATE'2026-11-29'
  AND u.billing_origin_product IN ('MODEL_SERVING', 'AI_GATEWAY')
GROUP BY ALL ORDER BY list_usd DESC;
```

Thanks for your help.

[Your name]
