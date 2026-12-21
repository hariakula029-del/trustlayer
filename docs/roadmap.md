# TrustLayer roadmap

- [x] Day 1: setup, data generator, raw warehouse, first SQL
- [x] Day 2: dbt staging, intermediate, star schema, SCD2 snapshot, incremental model, lineage
- [x] Day 3: semantic layer (KPIs), tests, Trust Score, analysis
  - [x] Revenue waterfall: naive vs trusted revenue, step by step
  - [x] Data incident drill (September 2026 cents incident)
  - [x] Plain-English KPI dictionary
- [ ] Day 4: Tableau dashboards, two AI analysts, accuracy benchmark
  - [ ] Trust-aware AI analyst that warns on low-trust numbers
- [ ] Day 5: results, Streamlit demo, README, interview prep
  - [ ] Cost-of-bad-data estimate
  - [ ] Run the dbt project on Snowflake (cloud warehouse)
  - [ ] GitHub Actions: run dbt tests on every push, badge in README
  - [ ] Publish the repository on GitHub
- [ ] Day 6: TrustLayer on real data
  - [ ] Run the data quality checks and Trust Score on a real public e-commerce dataset (Olist, about 100K orders; confirm license)
  - [ ] Document real problems found that were NOT planted
