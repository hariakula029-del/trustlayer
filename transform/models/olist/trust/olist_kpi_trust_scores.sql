-- olist_kpi_trust_scores: one Trust Score (0-100) per Olist KPI.
-- Same method as kpi_trust_scores (BrightCart):
--   penalty = % of data affected x weight, Trust Score = 100 - total penalty.

with rules as (

    select * from {{ ref('olist_kpi_trust_rules') }}

),

checks as (

    select * from {{ ref('olist_dq_checks') }}

),

penalties as (

    select
        r.metric_name,
        r.metric_label,
        r.check_id,
        c.check_name,
        r.why_it_matters,
        coalesce(c.failure_pct, 0)                      as failure_pct,
        coalesce(c.failure_pct, 0) * r.weight           as penalty
    from rules as r
    left join checks as c
        on r.check_id = c.check_id

),

scored as (

    select
        metric_name,
        metric_label,
        greatest(0, round(100 - sum(penalty), 1))       as trust_score,
        count(check_id)                                 as checks_applied,
        case when max(penalty) > 0 then arg_max(check_name, penalty) end
                                                        as main_issue,
        case when max(penalty) > 0 then arg_max(why_it_matters, penalty) end
                                                        as main_issue_explanation
    from penalties
    group by metric_name, metric_label

)

select
    metric_name,
    metric_label,
    trust_score,
    case
        when trust_score >= 95 then 'High'
        when trust_score >= 85 then 'Medium'
        else 'Low'
    end                                                 as trust_level,
    checks_applied,
    main_issue,
    main_issue_explanation,
    current_timestamp                                   as scored_at
from scored
order by trust_score
