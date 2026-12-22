# BrightCart KPI dictionary

*Built by a script on December 20, 2026 from the semantic layer and the Trust Score. Do not edit by hand: run `python scripts/make_kpi_dictionary.py`.*

Every number below has **one** official definition. Dashboards, analysts and the AI analyst all use these definitions, so the same question always gets the same answer.

**Trust levels:** High (95+) use with confidence · Medium (85–95) mention the caveat · Low (below 85) explain the gap before deciding anything

## Summary

| KPI | Question it answers | Current value | Trust | Owner |
|---|---|---|---|---|
| [Average satisfaction (CSAT)](#average_satisfaction) | How happy are customers after contacting support (1-5)? | 2.99 / 5 | 82.1 Low | Customer Support |
| [Support tickets](#support_tickets) | How many problems did customers report? | 5,946 | 99.0 High | Customer Support |
| [Average order value (AOV)](#average_order_value) | How much does a typical order bring in? | $107.31 | 99.8 High | Finance |
| [Gross margin](#gross_margin) | What share of each sales dollar is profit after product cost? | 50.5% | 88.5 Medium | Finance |
| [Gross profit](#gross_profit) | How much profit did products earn after their cost? | $2.19M | 88.5 Medium | Finance |
| [Net sales](#net_sales) | How much did we really sell? | $4.27M | 99.8 High | Finance |
| [Customer acquisition cost (CAC)](#customer_acquisition_cost) | How much does it cost to win one customer? | $42.32 | 82.3 Low | Marketing |
| [Customer lifetime value (LTV)](#customer_lifetime_value) | How much is a customer worth over time? | $211.22 | 85.0 Medium | Marketing |
| [Marketing spend](#marketing_spend) | How much did we spend on ads? | $525,107 | 98.2 High | Marketing |
| [New customers](#new_customers) | How many new people did we win? | 20,000 | 97.1 High | Marketing |
| [Repeat purchase rate](#repeat_purchase_rate) | What share of customers come back for a second order? | 55.4% | 95.0 High | Marketing |
| [Item refund rate](#item_refund_rate) | Which product categories get refunded most? | 9.8% | 98.9 High | Merchandising |
| [Completed orders](#completed_orders) | How many orders were paid, shipped and kept? | 39,782 | 100.0 High | Operations |
| [Late delivery rate](#late_delivery_rate) | How often do we break our delivery promise? | 13.5% | 100.0 High | Operations |
| [Refund rate](#refund_rate) | How often do customers send orders back? | 9.2% | 100.0 High | Operations |

## Definitions

<a id="average_satisfaction"></a>
### Average satisfaction (CSAT)

**Question:** How happy are customers after contacting support (1-5)?  
**Definition:** Average 1-5 survey score, among tickets that got an answer.  
**Owner:** Customer Support · **Metric name:** `average_satisfaction`  
**Current value:** 2.99 / 5 (all time)

**Formula:** **Satisfaction score sum** ÷ **Satisfaction responses**<br>• Satisfaction score sum: Sum of `satisfaction_score` in *support_tickets*<br>• Satisfaction responses: Count of `satisfaction_score` in *support_tickets*

**Trust:** **82.1 (Low)**. Main caveat: *Tickets without a satisfaction answer*. Only about 40% of customers answer - the score may not represent everyone.

<a id="support_tickets"></a>
### Support tickets

**Question:** How many problems did customers report?  
**Definition:**   
**Owner:** Customer Support · **Metric name:** `support_tickets`  
**Current value:** 5,946 (all time)

**Formula:** Count of `ticket_id` in *support_tickets*

**Trust:** **99.0 (High)**. Main caveat: *Tickets with impossible resolution time*. Some tickets have impossible timestamps.

<a id="average_order_value"></a>
### Average order value (AOV)

**Question:** How much does a typical order bring in?  
**Definition:** Net sales divided by completed orders.  
**Owner:** Finance · **Metric name:** `average_order_value`  
**Current value:** $107.31 (all time)

**Formula:** **Net sales** ÷ **Completed orders**<br>• Net sales: Sum of `net_sales` in *orders*<br>• Completed orders: Sum of `case when order_status = 'completed' then 1 else 0 end` in *orders*

**Trust:** **99.8 (High)**. Main caveat: *Amounts auto-corrected from cents*. Built on net sales.

<a id="gross_margin"></a>
### Gross margin

**Question:** What share of each sales dollar is profit after product cost?  
**Definition:** Gross profit divided by net sales, for completed orders where the product cost is known.  
**Owner:** Finance · **Metric name:** `gross_margin`  
**Current value:** 50.5% (all time)

**Formula:** **Gross profit** ÷ **Sales with known cost**<br>• Gross profit: Sum of `case when order_status = 'completed' then line_gross_profit end` in *order_items*<br>• Sales with known cost: Sum of `case when order_status = 'completed' and line_cost is not null then line_amount end` in *order_items*

**Trust:** **88.5 (Medium)**. Main caveat: *Sales with unknown product cost*. Margin can't be computed for sales with no product cost.

<a id="gross_profit"></a>
### Gross profit

**Question:** How much profit did products earn after their cost?  
**Definition:** Sales minus product cost, completed orders with known cost.  
**Owner:** Finance · **Metric name:** `gross_profit`  
**Current value:** $2.19M (all time)

**Formula:** Sum of `case when order_status = 'completed' then line_gross_profit end` in *order_items*

**Trust:** **88.5 (Medium)**. Main caveat: *Sales with unknown product cost*. Profit is understated when cost is unknown.

<a id="net_sales"></a>
### Net sales

**Question:** How much did we really sell?  
**Definition:** Subtotal minus discounts for completed orders. Excludes tax, shipping, cancelled and refunded orders.  
**Owner:** Finance · **Metric name:** `net_sales`  
**Current value:** $4.27M (all time)

**Formula:** Sum of `net_sales` in *orders*

**Trust:** **99.8 (High)**. Main caveat: *Amounts auto-corrected from cents*. Auto-corrected amounts are probably right but unconfirmed.

<a id="customer_acquisition_cost"></a>
### Customer acquisition cost (CAC)

**Question:** How much does it cost to win one customer?  
**Definition:** Marketing spend divided by new customers from paid channels.  
**Owner:** Marketing · **Metric name:** `customer_acquisition_cost`  
**Current value:** $42.32 (all time)

**Formula:** **Marketing spend** ÷ **New paid customers**<br>• Marketing spend: Sum of `spend` in *acquisition*<br>• New paid customers: Sum of `case when is_paid_channel then new_customers else 0 end` in *acquisition*

**Trust:** **82.3 (Low)**. Main caveat: *Customers without acquisition channel*. Customers with no channel can't be credited to any channel.

<a id="customer_lifetime_value"></a>
### Customer lifetime value (LTV)

**Question:** How much is a customer worth over time?  
**Definition:** Average lifetime net sales per customer with at least one order.  
**Owner:** Marketing · **Metric name:** `customer_lifetime_value`  
**Current value:** $211.22 (all time)

**Formula:** **Lifetime net sales** ÷ **Customers with orders**<br>• Lifetime net sales: Sum of `lifetime_net_sales` in *customers*<br>• Customers with orders: Sum of `case when total_orders > 0 then 1 else 0 end` in *customers*

**Trust:** **85.0 (Medium)**. Main caveat: *Customers without acquisition channel*. LTV by channel misses customers with no channel.

<a id="marketing_spend"></a>
### Marketing spend

**Question:** How much did we spend on ads?  
**Definition:** Ad spend across Google, Meta, TikTok and email.  
**Owner:** Marketing · **Metric name:** `marketing_spend`  
**Current value:** $525,107 (all time)

**Formula:** Sum of `spend` in *acquisition*

**Trust:** **98.2 (High)**. Main caveat: *Missing marketing spend days*. Missing days make spend look lower than it was.

<a id="new_customers"></a>
### New customers

**Question:** How many new people did we win?  
**Definition:** People who signed up, by signup date and acquisition channel.  
**Owner:** Marketing · **Metric name:** `new_customers`  
**Current value:** 20,000 (all time)

**Formula:** Sum of `new_customers` in *acquisition*

**Trust:** **97.1 (High)**. Main caveat: *Duplicate accounts merged by email*. Merging accounts by email is a rule and can be wrong.

<a id="repeat_purchase_rate"></a>
### Repeat purchase rate

**Question:** What share of customers come back for a second order?  
**Definition:** Share of customers with at least one order who ordered again.  
**Owner:** Marketing · **Metric name:** `repeat_purchase_rate`  
**Current value:** 55.4% (all time)

**Formula:** **Repeat customers** ÷ **Customers with orders**<br>• Repeat customers: Sum of `case when is_repeat_customer then 1 else 0 end` in *customers*<br>• Customers with orders: Sum of `case when total_orders > 0 then 1 else 0 end` in *customers*

**Trust:** **95.0 (High)**. Main caveat: *Duplicate accounts merged by email*. Wrongly merged or unmerged accounts change who counts as returning.

<a id="item_refund_rate"></a>
### Item refund rate

**Question:** Which product categories get refunded most?  
**Definition:** Share of product lines whose order was refunded. Use this (not refund_rate) to compare product categories, because one order can contain several categories.
  
**Owner:** Merchandising · **Metric name:** `item_refund_rate`  
**Current value:** 9.8% (all time)

**Formula:** **Refunded product lines** ÷ **Fulfilled product lines**<br>• Refunded product lines: Sum of `case when order_status = 'refunded' then 1 else 0 end` in *order_items*<br>• Fulfilled product lines: Sum of `case when order_status in ('completed', 'refunded') then 1 else 0 end` in *order_items*

**Trust:** **98.9 (High)**. Main caveat: *Sales of deleted products*. Refunds of deleted products can't be assigned to a category.

<a id="completed_orders"></a>
### Completed orders

**Question:** How many orders were paid, shipped and kept?  
**Definition:** Orders that were paid, shipped and not refunded.  
**Owner:** Operations · **Metric name:** `completed_orders`  
**Current value:** 39,782 (all time)

**Formula:** Sum of `case when order_status = 'completed' then 1 else 0 end` in *orders*

**Trust:** **100.0 (High)**. No known data quality issues.

<a id="late_delivery_rate"></a>
### Late delivery rate

**Question:** How often do we break our delivery promise?  
**Definition:** Orders delivered after the promised date, divided by delivered orders.  
**Owner:** Operations · **Metric name:** `late_delivery_rate`  
**Current value:** 13.5% (all time)

**Formula:** **Late deliveries** ÷ **Delivered orders**<br>• Late deliveries: Sum of `case when is_delivered_late then 1 else 0 end` in *orders*<br>• Delivered orders: Sum of `case when delivered_at is not null then 1 else 0 end` in *orders*

**Trust:** **100.0 (High)**. No known data quality issues.

<a id="refund_rate"></a>
### Refund rate

**Question:** How often do customers send orders back?  
**Definition:** Refunded orders divided by fulfilled orders (completed + refunded).  
**Owner:** Operations · **Metric name:** `refund_rate`  
**Current value:** 9.2% (all time)

**Formula:** **Refunded orders** ÷ **Fulfilled orders**<br>• Refunded orders: Sum of `case when order_status = 'refunded' then 1 else 0 end` in *orders*<br>• Fulfilled orders: Sum of `case when order_status in ('completed', 'refunded') then 1 else 0 end` in *orders*

**Trust:** **100.0 (High)**. No known data quality issues.
