import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { LogoMark } from "@/components/Logo";
import {
  Columns,
  GROUP_COLORS,
  GroupedBars,
  IntervalDots,
  Legend,
  LineChart,
  PALETTE,
  StackedBars,
  type LineSeries,
} from "@/components/research/charts";
import { ThemeToggle } from "@/components/theme";
import {
  COVERAGE,
  HEAVY_RAIN_DECADES,
  INPUT_GROUPS,
  INPUT_SHARES,
  LEADS,
  REGION_GAINS,
  RETURN_LEVELS,
  SKILL,
  RISK_SCORES,
  ENSO_RUNNING,
  MONSOON_REGIONS,
} from "@/lib/research-data";

export const metadata: Metadata = {
  title: "Research",
  description:
    "How much machine learning improves ECMWF forecasts over India (at places it has never seen), how honest the uncertainty bands are, and what 75 years of IMD data say about extreme rain.",
  openGraph: {
    title: "MeghDristi research: what the model learned, and what India's rain is doing",
    description: "Forecast skill at unseen places, calibrated uncertainty, and 1951-2025 trends in extreme rain.",
    url: "/research",
  },
  twitter: {
    title: "MeghDristi research: what the model learned, and what India's rain is doing",
    description: "Forecast skill at unseen places, calibrated uncertainty, and 1951-2025 trends in extreme rain.",
  },
};

const CONTENTS = [
  ["skill", "Forecast skill"],
  ["where", "Where it helps"],
  ["bands", "Uncertainty"],
  ["risk", "Risk levels"],
  ["trends", "Rain trends"],
  ["monsoon", "Monsoon and El Niño"],
  ["data", "Data and method"],
  ["limits", "Limits"],
] as const;

const x = LEADS.map((l) => `Day ${l}`);

/* Layout pieces: a narrow reading column for prose, wider figures. */

function Section({ id, n, title, children }: { id: string; n: number; title: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-6 border-t border-line pt-10 sm:pt-14">
      <p className="text-sm font-medium text-muted">{n}</p>
      <h2 className="mt-1 max-w-[40rem] font-serif text-[28px] font-semibold leading-[1.15] tracking-tight text-ink sm:text-[36px]">{title}</h2>
      <div className="mt-6">{children}</div>
    </section>
  );
}

function Prose({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`max-w-[40rem] space-y-5 font-serif text-[18px] leading-[1.7] text-ink ${className}`}>{children}</div>;
}

function Fig({ n, title, note, children }: { n: string; title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <figure className="mt-10 border-t-2 border-ink pt-3">
      <figcaption className="text-[15px] font-semibold text-ink">
        <span className="mr-2 text-muted">{n}</span>
        {title}
      </figcaption>
      <div className="mt-5">{children}</div>
      {note && <p className="mt-4 max-w-[46rem] text-[13px] leading-relaxed text-muted">{note}</p>}
    </figure>
  );
}

function Aside({ tone = "info", title, children }: { tone?: "info" | "warn"; title: string; children: ReactNode }) {
  return (
    <aside className={`border-l-[3px] py-1 pl-5 ${tone === "warn" ? "border-warn-ink" : "border-accent"}`}>
      <p className={`text-sm font-semibold ${tone === "warn" ? "text-warn-ink" : "text-accent-ink"}`}>{title}</p>
      <div className="mt-1.5 space-y-2 text-[15.5px] leading-relaxed text-ink">{children}</div>
    </aside>
  );
}

function Figure3({ value, unit, text }: { value: string; unit?: string; text: string }) {
  return (
    <div>
      <p className="font-serif text-[40px] font-semibold leading-none tracking-tight text-ink">
        {value}
        {unit && <span className="ml-1.5 font-sans text-base font-medium text-muted">{unit}</span>}
      </p>
      <p className="mt-2 text-sm leading-snug text-muted">{text}</p>
    </div>
  );
}

function skillSeries(key: keyof typeof SKILL): LineSeries[] {
  const col: Record<string, string> = PALETTE;
  return SKILL[key].series.map((s) => ({
    key: s.key,
    label: s.label,
    color: col[s.key],
    values: s.values,
    dashed: s.key === "raw" || s.key === "unseen",
    bold: s.key === "ml",
  }));
}

export default function ResearchPage() {
  const seriesLegend = skillSeries("tmax").map((s) => ({ label: s.label, color: s.color, dashed: s.dashed }));
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-5 py-3">
          <Link href="/" className="flex items-center gap-2.5" aria-label="MeghDristi, back to the map">
            <LogoMark size={30} idPrefix="hd" />
            <span className="text-[16px] font-semibold tracking-tight text-ink">MeghDristi</span>
          </Link>
          <span className="ml-1 hidden text-sm text-muted sm:inline">/ Research</span>
          <div className="ml-auto flex items-center gap-1">
            <Link href="/district" className="rounded-full px-3 py-1.5 text-sm font-medium text-muted hover:text-ink max-sm:hidden">
              Districts
            </Link>
            <Link href="/" className="rounded-full px-3 py-1.5 text-sm font-medium text-accent hover:underline">
              Open the map →
            </Link>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 pb-20">
        {/* opening */}
        <div className="pb-12 pt-12 sm:pb-16 sm:pt-20">
          <p className="text-sm text-muted">Research note · 21 December 2026</p>
          <h1 className="mt-4 max-w-[46rem] font-serif text-[40px] font-semibold leading-[1.08] tracking-tight text-ink sm:text-[60px]">
            What the model learned, and what India&apos;s rain is doing
          </h1>
          <p className="mt-6 max-w-[40rem] font-serif text-[21px] leading-[1.55] text-muted">
            MeghDristi takes the ECMWF weather forecast and corrects it with a machine-learning model that has learned, from 18 months of past forecasts
            set against IMD observations, how ECMWF is wrong over different terrain. This note shows how well that works and how honest its
            uncertainty is. It also reports, from the same observations, how extreme rainfall has changed since 1951.
          </p>

          <div className="mt-12 grid gap-x-10 gap-y-8 border-t border-line pt-8 sm:grid-cols-2 lg:grid-cols-4">
            <Figure3 value="25%" text="lower error in maximum temperature than raw ECMWF at day 3, at places the model was never trained on." />
            <Figure3 value="0.51" unit="vs 0.33" text="maximum-temperature skill at day 3: MeghDristi against ECMWF with a simple bias correction." />
            <Figure3 value="77–80%" text="of real values fall inside the 80% band after calibration, on days 1 to 7. Before it, 67–72%." />
            <Figure3 value="+0.11" unit="°C / decade" text="warm-season wet-bulb temperature, a measure of humid heat, across lowland India, 1980–2025." />
          </div>

          <nav aria-label="Contents" className="mt-10 flex flex-wrap gap-x-6 gap-y-2 text-sm">
            {CONTENTS.map(([id, label], i) => (
              <a key={id} href={`#${id}`} className="text-accent hover:underline">
                <span className="mr-1.5 text-muted">{i + 1}</span>
                {label}
              </a>
            ))}
          </nav>
        </div>

        {/* 1 */}
        <Section id="skill" n={1} title="Better than raw ECMWF at every lead, and better than a bias-corrected one">
          <Prose>
            <p>
              The yardstick is the <strong>skill score</strong>: 1 is a perfect forecast, 0 is no better than the average for the date (climatology),
              and below 0 is worse than that. The truth is IMD&apos;s gridded observations.
            </p>
            <p>
              Raw ECMWF is not a fair opponent. Against IMD&apos;s grid it runs about 0.8 °C too cold by day and 0.7 °C too warm by night, so it scores
              below climatology. Subtracting each place&apos;s average error already fixes most of that, so{" "}
              <strong>bias-corrected ECMWF is the bar to beat</strong>.
            </p>
          </Prose>

          <Fig
            n="Figure 1"
            title="Forecast skill by lead time"
            note="100 locations, August 2024 to July 2025 (the span of the ECMWF archive), scored on identical day-and-place pairs. Temperature is scored below 1,000 m only, because IMD's temperature grid is too smooth to be a fair truth in the mountains. Hover a point for its value."
          >
            <div className="mb-5">
              <Legend items={seriesLegend} />
            </div>
            <div className="grid gap-8 lg:grid-cols-3">
              {(["tmax", "tmin", "rain"] as const).map((k) => (
                <div key={k}>
                  <p className="mb-2 text-sm font-medium text-ink">{SKILL[k].title}</p>
                  <LineChart
                    x={x}
                    series={skillSeries(k)}
                    yMin={k === "rain" ? -0.2 : -0.6}
                    yMax={k === "rain" ? 0.3 : 0.8}
                    yTicks={k === "rain" ? [-0.2, -0.1, 0, 0.1, 0.2, 0.3] : [-0.6, -0.3, 0, 0.3, 0.6]}
                    format={(v) => v.toFixed(1)}
                    tipFormat={(v) => v.toFixed(2)}
                    zeroLabel="climatology"
                    label={`${SKILL[k].title} skill by lead`}
                  />
                </div>
              ))}
            </div>
          </Fig>

          <div className="mt-10 grid gap-8 md:grid-cols-3">
            <div>
              <h3 className="text-sm font-semibold text-ink">Temperature</h3>
              <p className="mt-2 text-[15.5px] leading-relaxed text-ink">
                At seen places the model scores 0.65 at day 1 and 0.32 at day 7 for maximum temperature, against 0.47 and 0.00 for bias-corrected
                ECMWF. For minimum temperature it is 0.68 and 0.41 against 0.53 and 0.31.
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-ink">New places</h3>
              <p className="mt-2 text-[15.5px] leading-relaxed text-ink">
                Most of India has no forecast history, so the dashed purple line leaves a whole 10° by 10° block out of training. Maximum temperature
                still beats bias correction at every lead. Minimum temperature beats it at day 1, ties at day 3 and falls behind from day 5.
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-ink">Rain</h3>
              <p className="mt-2 text-[15.5px] leading-relaxed text-ink">
                Daily rain is the hard one: skill is 0.22 at day 1 and 0.07 at day 7. Raw ECMWF is no better than climatology from day 3, so the
                correction matters most here, but the absolute skill stays modest.
              </p>
            </div>
          </div>
        </Section>

        {/* 2 */}
        <Section id="where" n={2} title="Largest gains on the coast, in the south and in the northeast">
          <Prose>
            <p>
              At places the model has never seen, it cuts the day-3 error of maximum temperature by 25% and of minimum temperature by 28%, with a
              smaller 9% for rain. The gain is not even across the country: it is largest where ECMWF&apos;s coarse grid misrepresents the land (the
              Western Ghats, the coast, the hills of the northeast) and smallest on the plains of the northwest and centre.
            </p>
          </Prose>

          <Fig
            n="Figure 2"
            title="Cut in forecast error against raw ECMWF, day 3, by region"
            note="Share by which the root-mean-square error is lower than raw ECMWF's, at 100 held-out locations (77 for temperature). Rain has few locations per region, so read its bars loosely."
          >
            <div className="mb-5">
              <Legend items={[{ label: "Maximum temperature", color: PALETTE.tmax }, { label: "Minimum temperature", color: PALETTE.tmin }, { label: "Rain", color: PALETTE.rain }]} />
            </div>
            <GroupedBars
              label="Reduction in forecast error against raw ECMWF by region"
              max={60}
              bars={[
                { label: "Maximum temperature", color: PALETTE.tmax },
                { label: "Minimum temperature", color: PALETTE.tmin },
                { label: "Rain", color: PALETTE.rain },
              ]}
              rows={REGION_GAINS.map((r) => ({ name: r.region, values: [r.tmax, r.tmin, r.rain] }))}
            />
          </Fig>

          <div className="mt-10 grid gap-8 md:grid-cols-2">
            <Aside title="What it changes">
              <p>
                Below 500 m the model makes nights about 1 °C cooler than ECMWF. At 500–1,000 m it makes days about 2 °C warmer, which is consistent
                with the height difference between a model grid cell and IMD&apos;s smoother grid.
              </p>
              <p>For rain it trims ECMWF&apos;s amounts between 200 and 2,000 m by 0.3 to 1.9 mm a day on average.</p>
            </Aside>
            <Aside tone="warn" title="Where it does not win">
              <p>
                In the northwest, maximum temperature gains only 11%, and bias correction that uses a place&apos;s own history still scores higher for
                minimum temperature overall (0.46 against 0.40 at day 3). New places do not have such a history, which is the case the model is built for.
              </p>
            </Aside>
          </div>

          <figure className="mt-10 border-t-2 border-ink pt-3">
            <figcaption className="text-[15px] font-semibold text-ink">
              <span className="mr-2 text-muted">Figure 3</span>
              Where the model helps, place by place
            </figcaption>
            <div className="mt-5 overflow-hidden rounded border border-line bg-white">
              <Image
                src="/research/explain_skill_map.png"
                alt="Three maps of India with a dot for each test location, coloured by how much the model reduces forecast error against raw ECMWF for maximum temperature, minimum temperature and rain at day 3"
                width={1870}
                height={715}
                sizes="(min-width: 1024px) 1000px, 100vw"
                className="h-auto w-full dark:brightness-90"
              />
            </div>
            <p className="mt-4 text-[13px] text-muted">Each dot is one held-out location, green where the model reduces error against raw ECMWF and red where it increases it.</p>
          </figure>

          <h3 className="mt-14 font-serif text-2xl font-semibold text-ink">What the model looks at</h3>
          <Prose className="mt-4">
            <p>
              The share of the model&apos;s decisions (mean absolute tree contribution, the quantity TreeSHAP reports) that comes from each group of inputs.
              The ECMWF forecast of the variable itself is the largest single input for temperature, but terrain and land cover together carry
              about 30% to 36%, which is what lets it work at places it has no history for. For rain, ECMWF&apos;s other variables, such as humidity and pressure, matter most.
            </p>
          </Prose>
          <Fig
            n="Figure 4"
            title="Where the model's decisions come from, day 3"
            note="A guide to where the model looks, not a statement of cause: correlated inputs share credit, and the shares are measured on the training data."
          >
            <ul className="mb-5 flex flex-wrap gap-x-5 gap-y-2 text-[13px] text-ink">
              {INPUT_GROUPS.map((g, i) => (
                <li key={g.key} className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-sm" style={{ background: GROUP_COLORS[i] }} />
                  {g.label}
                </li>
              ))}
            </ul>
            <StackedBars
              label="Share of the model's decisions by input group, day 3"
              groups={INPUT_GROUPS.map((g) => g.label)}
              colors={GROUP_COLORS}
              rows={INPUT_SHARES.map((r) => ({ name: r.target, values: [...r.values] }))}
            />
          </Fig>
        </Section>

        {/* 3 */}
        <Section id="bands" n={3} title="A band that is right as often as it says">
          <Prose>
            <p>
              Every forecast on the map comes with a range, not just a number: a low (10th percentile), a middle and a high (90th percentile) value.
              A range is only useful if it is honest, so the 80% band should contain the real value 80% of the time.
            </p>
            <p>
              The raw quantile model is overconfident, with bands that catch the truth only 67–72% of the time. Calibration on the newest 90 days of
              observations (conformalised quantile regression) widens the bands just enough to restore the promised coverage.
            </p>
          </Prose>
          <div className="mt-8 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:max-w-xl">
            <Figure3 value="3.4–4.3" unit="°C" text="mean width of the calibrated 80% band for maximum temperature, days 1 to 7." />
            <Figure3 value="5.1" unit="°C" text="width of a band built from climatology alone. The model's band is 15–33% tighter at the same coverage." />
          </div>
          <Fig
            n="Figure 5"
            title="Share of real values inside the 80% band, maximum temperature"
            note="Seen locations, 100 places, August 2024 to July 2025. The dashed line is the promise."
          >
            <div className="mb-4">
              <Legend
                items={[
                  { label: "Calibrated", color: PALETTE.ml },
                  { label: "Before calibration", color: PALETTE.raw, dashed: true },
                  { label: "Target (80%)", color: "var(--ink)", dashed: true },
                ]}
              />
            </div>
            <div className="max-w-xl">
              <LineChart
                label="Coverage of the 80% band, before and after calibration"
                x={x}
                yMin={60}
                yMax={85}
                yTicks={[60, 65, 70, 75, 80, 85]}
                format={(v) => `${v}%`}
                series={[
                  { key: "t", label: "Target", color: "var(--ink)", values: [...COVERAGE.target], dashed: true, markers: false },
                  { key: "r", label: "Before calibration", color: PALETTE.raw, values: [...COVERAGE.raw], dashed: true },
                  { key: "c", label: "Calibrated", color: PALETTE.ml, values: [...COVERAGE.calibrated], bold: true },
                ]}
              />
            </div>
          </Fig>
        </Section>

        {/* 4 */}
        <Section id="risk" n={4} title="Risk levels: good on cold waves, cautious on heat and heavy rain">
          <Prose>
            <p>
              The map also turns the range into a chance that a place meets IMD&apos;s criterion for a heat wave, a cold wave or a day of heavy rain
              (64.5 mm or more): <em>possible</em> (10–50%), <em>likely</em> (50–90%) or <em>very likely</em>. To check it, each three-month block
              from February 2024 to September 2025 was predicted by models that had not seen it.
            </p>
          </Prose>
          <Fig
            n="Table 1"
            title="Events caught and false alarms, one day ahead"
            note="At 100 locations (temperature below 1,000 m). Caught: share of observed events that were flagged. False: share of flags where nothing happened. Raw ECMWF is flagged when its single value meets the criterion."
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[30rem] text-left text-[14px] tabular-nums">
                <thead className="text-muted">
                  <tr className="border-b border-line">
                    <th className="py-2 pr-3 font-medium">Hazard</th>
                    <th className="py-2 pr-3 font-medium">Observed</th>
                    <th className="py-2 pr-3 font-medium">Risk levels: caught / false</th>
                    <th className="py-2 font-medium">Raw ECMWF: caught / false</th>
                  </tr>
                </thead>
                <tbody>
                  {RISK_SCORES.map((r) => (
                    <tr key={r.hazard} className="border-b border-line">
                      <th scope="row" className="py-2 pr-3 font-semibold">
                        {r.hazard}
                      </th>
                      <td className="py-2 pr-3">{r.events} place-days</td>
                      <td className="py-2 pr-3">{r.levels}</td>
                      <td className="py-2">{r.raw}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Fig>
          <Prose className="mt-8">
            <p>
              The levels mean what they say: on days marked <em>possible</em>, the event happened 44% of the time for heat, 19% for cold and 26% for
              heavy rain. Cold waves marked <em>very likely</em> happened 97% of the time.
            </p>
            <p>
              They also miss a lot. More than half of heat-wave and heavy-rain days are not flagged at all, and heavy rain never reaches
              <em> likely</em>. Read an unflagged place as &ldquo;no strong signal&rdquo;, not as safe.
            </p>
          </Prose>
        </Section>

        {/* 5 */}
        <Section id="trends" n={5} title="Seasonal totals barely move. Whether downpours have grown is unsettled.">
          <Prose>
            <p>
              The same IMD data, 1951 to 2025, can also say what has happened to rainfall. The tests allow for year-to-year memory in the series
              (Hamed and Rao&apos;s modified Mann-Kendall test), estimate the slope with Theil and Sen&apos;s method, and control the share of false
              discoveries across thousands of cells (Benjamini-Hochberg, 10%), so a map full of dots is not just noise. The{" "}
              <Link href="/climate" className="text-accent underline">
                climate explorer
              </Link>{" "}
              shows these trends, and those in temperature and humid heat, cell by cell.
            </p>
            <p>
              Monsoon totals change little in most regions, a few millimetres a decade. The northeast is the exception, drier by about 22 mm a
              decade, just short of significance. Days of very heavy rain are harder to read.
            </p>
            <p>
              In IMD&apos;s grid they rise sharply in central India (Figure 6), as has been widely reported. But the whole rise is a step in the
              1970s: from 1981 there is no trend. The ERA5-Land reanalysis, which does not depend on India&apos;s changing gauge network, shows no
              rise either; over 1951–2025 it shows a fall. Lin and Huybers (2019) found that changes in which gauges report can produce just such a
              jump. Reanalysis rain is not the truth, especially before satellites, so the question is open, but the rise should not be quoted as
              established.
            </p>
          </Prose>

          <div className="mt-2 grid gap-x-12 lg:grid-cols-2">
            <Fig
              n="Figure 6"
              title="Central India: days with 150 mm or more, summed over the region"
              note="Box 18–28° N, 74.5–86.5° E, an approximation of the domain in Roxy et al. (2017). The slope is +18.6 days a decade over 1951–2025, with a change point in 1981; from 1981 it is −3, no trend. *2021 to 2025 only."
            >
              <Columns
                label="Days with at least 150 mm of rain per year in central India, by decade"
                items={HEAVY_RAIN_DECADES.map((d) => ({ label: d.label, value: d.value }))}
                yMax={380}
                marker={{ before: 3, text: "1981 change point" }}
              />
            </Fig>
            <Fig
              n="Figure 7"
              title="Has the 50-year one-day downpour got heavier?"
              note="Ratio of the 50-year return level of the wettest day of the year, 1991–2025 against 1951–1990, from a pooled extreme-value fit; bars are 95% intervals. Blue means heavier, orange lighter. It rests on the same gauge grid as Figure 6."
            >
              <IntervalDots
                label="Ratio of 50-year one-day rainfall return levels, recent against earlier period, by region"
                min={0.82}
                max={1.28}
                rows={RETURN_LEVELS.map((r) => ({ name: r.region, ratio: r.ratio, lo: r.lo, hi: r.hi }))}
              />
            </Fig>
          </div>

          <figure className="mt-10 border-t-2 border-ink pt-3">
            <figcaption className="text-[15px] font-semibold text-ink">
              <span className="mr-2 text-muted">Figure 8</span>
              Trend per decade in six rainfall measures
            </figcaption>
            <div className="mt-5 overflow-hidden rounded border border-line bg-white">
              <Image
                src="/research/trends_imd_rain_maps.png"
                alt="Six maps of India showing the trend per decade in annual rainfall, monsoon rainfall, the wettest day of the year, days above the 95th percentile, days above the 99th percentile and rain per wet day, with dots where the trend stays significant after correcting for multiple tests"
                width={1760}
                height={1210}
                sizes="(min-width: 1024px) 1000px, 100vw"
                className="h-auto w-full dark:brightness-90"
              />
            </div>
            <p className="mt-4 text-[13px] text-muted">
              Each 0.25° cell. Blue is wetter (more, or heavier), red drier. Dots mark cells that stay significant after the false-discovery correction.
            </p>
          </figure>

          <div className="mt-12 grid gap-x-10 gap-y-8 border-t border-line pt-8 md:grid-cols-3">
            <Figure3 value="+0.076" unit="°C / decade" text="rise in India's mean maximum temperature below 1,000 m, 1951–2025 (p < 0.001); +0.071 for minimum." />
            <Figure3 value="1998–99" text="the years in which a step is detected in temperature (about +0.35 °C for maximum, +0.40 °C for minimum)." />
            <Figure3 value="25%" text="of cells show a significant change in rain per wet day (FDR 10%), the most of any index; days above the 99th percentile: 3%." />
          </div>

          <div className="mt-10 max-w-[44rem]">
            <Aside tone="warn" title="Read with care">
              <p>
                Grids built from a changing station network can show steps that are not weather. A cross-check against ERA5-Land does not support the
                rise in central India&apos;s heavy-rain days, and the temperature steps of 1998–99 have not been separated from changes in the
                observing system. The numbers here are what IMD&apos;s product says, not a finished attribution.
              </p>
            </Aside>
          </div>
        </Section>

        {/* 6 */}
        <Section id="monsoon" n={6} title="El Niño still shapes the monsoon. The Indian Ocean adds little.">
          <Prose>
            <p>
              June to September rainfall, 1951 to 2025, set against two ocean patterns: the El Niño index for the Pacific (Niño-3.4) and the Indian
              Ocean Dipole. Together they account for about 35% of the year-to-year swing in all-India rainfall, almost all of it El Niño: a warm
              Pacific means a weaker monsoon. These are same-season links, so they describe a monsoon and do not forecast it.
            </p>
            <p>
              The country also splits into five regions that behave alike. The split stays nearly the same when the years are reshuffled; asking
              for six or more does not.
            </p>
          </Prose>

          <figure className="mt-10 border-t-2 border-ink pt-3">
            <figcaption className="text-[15px] font-semibold text-ink">
              <span className="mr-2 text-muted">Figure 9</span>
              Five monsoon rainfall regions
            </figcaption>
            <div className="mt-5 max-w-xl overflow-hidden rounded border border-line bg-white">
              <Image
                src="/research/monsoon_regions.png"
                alt="Map of India split into five regions: the western Himalaya, the dry northwest, the central core, a wet group covering the northeast, Bengal and the west coast, and the southern peninsula"
                width={825}
                height={880}
                sizes="(min-width: 640px) 576px, 100vw"
                className="h-auto w-full dark:brightness-90"
              />
            </div>
            <p className="mt-4 text-[13px] text-muted">
              Grouped by seasonal cycle, amount and year-to-year behaviour. Location was not an input. Boundaries between regions are gradual, not
              sharp.
            </p>
          </figure>

          <Fig
            n="Table 2"
            title="Link with each ocean, holding the other fixed"
            note="Partial correlation over 75 monsoons, trends removed. The last column is the share of year-to-year variance that the two indices explain together."
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[26rem] text-left text-[14px] tabular-nums">
                <thead className="text-muted">
                  <tr className="border-b border-line">
                    <th className="py-2 pr-3 font-medium">Region</th>
                    <th className="py-2 pr-3 font-medium">El Niño</th>
                    <th className="py-2 pr-3 font-medium">Indian Ocean</th>
                    <th className="py-2 font-medium">Explained</th>
                  </tr>
                </thead>
                <tbody>
                  {MONSOON_REGIONS.map((r) => (
                    <tr key={r.name} className="border-b border-line">
                      <th scope="row" className="py-2 pr-3 font-semibold">
                        {r.name}
                      </th>
                      <td className="py-2 pr-3">{r.nino}</td>
                      <td className="py-2 pr-3">{r.dmi}</td>
                      <td className="py-2">{r.explained}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Fig>

          <figure className="mt-10 border-t-2 border-ink pt-3">
            <figcaption className="text-[15px] font-semibold text-ink">
              <span className="mr-2 text-muted">Figure 10</span>
              Where the link is, cell by cell
            </figcaption>
            <div className="mt-5 overflow-hidden rounded border border-line bg-white">
              <Image
                src="/research/monsoon_correlations.png"
                alt="Two maps of India: monsoon rainfall correlation with El Niño is negative across most of the country and significant in many places; correlation with the Indian Ocean Dipole is weak and nowhere significant"
                width={1320}
                height={660}
                sizes="(min-width: 1024px) 1000px, 100vw"
                className="h-auto w-full dark:brightness-90"
              />
            </div>
            <p className="mt-4 text-[13px] text-muted">
              Brown: less rain when the index is high. Dots mark cells that stay significant after the false-discovery correction (35% for El Niño,
              none for the Indian Ocean).
            </p>
          </figure>

          <Fig
            n="Figure 11"
            title="Has the El Niño link weakened? All India, 21-year windows"
            note="Correlation between monsoon rainfall and Niño-3.4, plotted at the middle year of each window. More negative means a stronger link."
          >
            <div className="max-w-xl">
              <LineChart
                label="Running 21-year correlation of all-India monsoon rainfall with Niño-3.4"
                x={ENSO_RUNNING.map((_, i) => String(1961 + i))}
                xEvery={9}
                yMin={-1}
                yMax={0.2}
                yTicks={[-1, -0.8, -0.6, -0.4, -0.2, 0, 0.2]}
                format={(v) => v.toFixed(1)}
                tipFormat={(v) => v.toFixed(2)}
                series={[{ key: "enso", label: "Niño-3.4", color: PALETTE.ml, values: [...ENSO_RUNNING], bold: true, markers: false }]}
              />
            </div>
          </Fig>
          <Prose className="mt-8">
            <p>
              It faded to -0.23 around 2000, which is what studies written then reported, and is back near -0.65 in the latest windows. A link that
              never changed would still swing this much about one time in four, so these data do not show a lasting weakening. They are also too
              short to rule out a modest one.
            </p>
          </Prose>
        </Section>

        {/* 7 */}
        <Section id="data" n={7} title="How the numbers were kept honest">
          <div className="grid gap-x-10 gap-y-8 md:grid-cols-2">
            {[
              ["No peeking", "Statistical baselines train on 1981–2018, tune on 2019–2021 and are scored on 2022–2025. Forecast tests roll month by month with a 7-day gap, and a model may only read observations up to the day before it issues the forecast."],
              ["New places", "To test places with no history, a whole 10° by 10° block around each test location is removed from training, so neighbours cannot leak the answer."],
              ["Gaps in the rain grid", "130 cells have whole years of exactly 0 mm, which no real place gets. Those 2,124 cell-years are treated as missing, not as dry. Another 855 cell-days above 400 mm are flagged for review, not deleted."],
              ["Mountains", "IMD's 1° temperature differs from ERA5 by about 5 °C at 1,000–2,500 m, so the site shows no MeghDristi temperature above 1,000 m (raw ECMWF is still available there)."],
            ].map(([h, t]) => (
              <div key={h}>
                <h3 className="text-sm font-semibold text-ink">{h}</h3>
                <p className="mt-2 text-[15.5px] leading-relaxed text-ink">{t}</p>
              </div>
            ))}
          </div>

          <h3 className="mt-14 font-serif text-2xl font-semibold text-ink">From forecast to map</h3>
          <ol className="mt-5 grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["ECMWF forecast", "The latest IFS forecast for seven days, fetched through Open-Meteo."],
              ["Add the land", "Terrain, land cover and each cell's local climate and season."],
              ["Correct with LightGBM", "Quantile models give the low, middle and high value for each cell and day."],
              ["Calibrate", "Bands are widened so they hold as often as they claim."],
              ["Publish", "Each issue is stored in a database and drawn on the map."],
            ].map(([h, t], i) => (
              <li key={h} className="border-t-2 border-ink pt-3">
                <span className="text-sm font-medium text-muted">{i + 1}</span>
                <p className="mt-1 text-[15px] font-semibold text-ink">{h}</p>
                <p className="mt-1 text-[13.5px] leading-snug text-muted">{t}</p>
              </li>
            ))}
          </ol>
        </Section>

        {/* 8 */}
        <Section id="limits" n={8} title="What this does not show yet">
          <ul className="max-w-[44rem] space-y-3 text-[16px] leading-relaxed text-ink">
            {[
              "The scored period is short: 12 months and 100 places, with one monsoon. The new-place test uses 77 places for temperature, six each in the northeast and the Gangetic plain, and there are no confidence intervals yet on the regional bars.",
              "The skill scores are for daily values. Extremes are judged only through the risk levels, and a squared-error score flatters cautious forecasts.",
              "Humidity, wind and pressure on the map are raw ECMWF: not yet corrected, and not yet scored against observations.",
              "The model's settings were fixed in advance and never tuned, so these numbers are a floor, not a ceiling.",
              "IMD's grid is the truth throughout. Where it is smoother than reality (mountains, coasts), a better forecast can score worse.",
              "This is a research product. It is not an official warning or advisory: for those, see the India Meteorological Department.",
            ].map((t) => (
              <li key={t} className="flex gap-3">
                <span aria-hidden="true" className="mt-[11px] h-1 w-1 shrink-0 rounded-full bg-ink" />
                {t}
              </li>
            ))}
          </ul>
        </Section>

        <footer className="mt-16 border-t border-line pt-8">
          <div className="flex flex-col gap-6 md:flex-row md:items-start md:justify-between">
            <div className="max-w-2xl text-[13px] leading-relaxed text-muted">
              <p className="font-semibold text-ink">Data and credits</p>
              <p className="mt-2">
                Observations: IMD gridded rainfall and temperature. Forecasts: ECMWF IFS, via Open-Meteo (CC BY 4.0, non-commercial use). Reanalysis: ERA5
                and ERA5-Land from Copernicus. Boundaries: Survey of India, via the National Water Data Portal. Place names: GeoNames (CC BY 4.0).
                Terrain and land cover from public Google Earth Engine datasets.
              </p>
            </div>
            <Link href="/" className="inline-flex shrink-0 items-center gap-2 self-start rounded-lg bg-accent px-5 py-2.5 text-[15px] font-medium text-on-accent transition hover:opacity-90">
              Open the forecast map →
            </Link>
          </div>
        </footer>
      </main>
    </div>
  );
}
