# RQ2: what the numbers say (2026-12-22)

Tables and figures are in `monsoon.md`. Question: how much of the year-to-year monsoon (June-September) rainfall do
ENSO and the Indian Ocean Dipole (IOD) explain, by region, and is the ENSO link weakening?

## Findings

1. **Five regions hold up; more do not.** With years resampled, the clustering keeps almost the same map at 4 and 5
   regions (adjusted Rand 0.85 and 0.87) and falls to 0.58-0.67 from 6 on. The five are: a western Himalayan group
   where June-September is a minor season (33% of annual rain), the dry northwest (88% of its rain in the monsoon,
   varying 31% from year to year), the central monsoon core, a wet and steady group (northeast, Bengal and the west
   coast, 8% variation) and the drier southern peninsula. Location was not an input, yet the regions come out largely
   contiguous. The silhouette values (0.25-0.29) say the boundaries are gradual, not sharp.
2. **ENSO explains about a third of all-India monsoon variance; the IOD adds little.** Holding the IOD fixed, the
   correlation with Nino-3.4 is -0.57 [-0.70, -0.41]: warm Pacific, weaker monsoon. Both indices together explain 35%
   (21-52). By region: southern peninsula 27%, central core 23%, northwest 18%, wet group 11%, western Himalaya 1%.
3. **The IOD link is not established here.** Holding ENSO fixed, its correlation is +0.16 [-0.12, +0.41] for all India
   and no cell survives the false-discovery control. The two indices move together (+0.49), so on its own the IOD even
   looks mildly negative (-0.17). The hypothesis that the IOD compensates for a weaker ENSO link has no support in
   these data beyond its sign.
4. **The "weakening ENSO link" is within what chance would produce.** All India: -0.66 up to 1980 against -0.52
   from 1981, a change of +0.13 [-0.16, +0.41]. The 21-year running correlation did fade to -0.23 around 2000, which
   is what studies from that period saw, but it is back near -0.65 in the latest windows. A correlation that never
   changed would give swings this large about one time in four (p = 0.24). No region shows a change that clears its
   own interval.

## What this does not show

- Same-season relationships only. Nothing here forecasts a monsoon from conditions before June.
- 75 monsoons are a short record for judging a change in correlation; a real but modest weakening could not be
  detected. "Not detected" is not "did not happen".
- Regions are not compared with IMD's 36 meteorological subdivisions (no boundary file for them), and causal
  discovery (PCMCI, the stretch goal) was not attempted.
- Only Nino-3.4 and the DMI are used, both from HadISST; other ocean patterns are left out.
- The many intervals are not adjusted for being read together; only the cell maps are FDR-controlled.
