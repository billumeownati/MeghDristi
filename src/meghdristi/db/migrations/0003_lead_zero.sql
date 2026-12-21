-- Lead 0 is the issue day itself ("Today"): shown as the raw ECMWF forecast only (the correction model covers days 1-7).

alter table forecast_grids drop constraint forecast_grids_lead_check;
alter table forecast_grids add constraint forecast_grids_lead_check check (lead between 0 and 16);
