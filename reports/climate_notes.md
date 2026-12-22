# Humid heat and the heavy-rain step: what the numbers say (2026-12-22)

Tables are in `climate.md`. Run: `meghdristi data heat-fields`, then `meghdristi eda climate`. Source for the new
figures: ERA5-Land, a reanalysis, at the IMD 0.25 degree grid points.

## Findings

1. **The rise in very heavy rain is not confirmed.** This corrects what `trends_imd_notes.md` reported.
   - IMD: days of 150 mm or more over central India are 52% more frequent from 1981 than before (188 to 285 a year).
   - ERA5-Land: the same count is 23% lower (251 to 193). All-India counts at 100 and 150 mm also go opposite ways.
   - From 1981 to 2025, IMD itself has **no trend** in central India: +0 days a decade at 100 mm (p 1.0), -3 at 150 mm.
     The whole rise is one step in the 1970s.
   - The two sources agree fairly well on which years were wet (correlation of year-to-year changes 0.55 to 0.67), so
     ERA5-Land is not simply noise. They disagree on the long-term change.
   - Lin and Huybers (2019, Geophysical Research Letters, doi:10.1029/2018GL079709) applied IMD's interpolation to
     satellite rain with the changing gauge network, and found that the network alone produces a jump toward heavier
     extremes after 1975. Trends across it are suspect; trends after it are not significant. Our pattern matches.
   - A study from 2023 (doi:10.1038/s41612-023-00450-y) is reported to find that IMD's extreme-event trend for
     1951-2005 agrees with a fixed-station dataset. I saw only a search summary of it. The question is not closed.
2. **Humid heat has risen.** April to September wet-bulb temperature, lowland India: +0.11 degC a decade over 1980-2025
   (p < 0.001), and positive in every region. 4,076 of 4,173 lowland cells are significant after FDR.
3. **Days of wet-bulb 28 degC or more are increasing where they happen at all**: +0.47 a decade on the all-India
   average (p 0.005), +1.06 in West Bengal and the Gangetic plain (from a mean of 10.5 a year). Days of 30 degC or more
   are too rare in this data to say anything. The regional series have breaks between 2005 and 2009.
4. **Days of 40 degC or more have not increased in this data** (-1.25 a decade, p 0.10), and no cell shows a
   significant rise, although IMD's mean maximum temperature rises 0.076 degC a decade since 1951. Different periods,
   different sources and a different measure; not reconciled here.

## Caveats

- **ERA5-Land is not the truth.** Its rain and humidity come from a weather model. Before 1979 there are no satellites
  to constrain it, so its own long-term rain changes can be artifacts too. It is a second opinion, not a referee.
- Wet-bulb uses Stull's formula with the day's highest temperature and mean dew point, so it estimates the daily
  maximum, and it assumes sea-level pressure (hence the 1,000 m limit). ERA5-Land tends to be smoother than stations;
  counts above a fixed threshold are sensitive to a bias of a few tenths of a degree. Trust the trends more than the
  counts.
- UTC days.
- The regions are rectangles (see `trends_imd_notes.md`).

## Next

A fixed-station rainfall record (or IMD's station data) is what would settle finding 1.
