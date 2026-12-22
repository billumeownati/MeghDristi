-- ml_mean is the expected rainfall (models/rain_amount.py): what the rain map shows instead of the median.

alter table forecast_grids drop constraint forecast_grids_product_check;
alter table forecast_grids add constraint forecast_grids_product_check
    check (product ~ '^(ml_(p10|p50|p90|mean)|ecmwf_raw|risk_[a-z0-9_]+)$');
