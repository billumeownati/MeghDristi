import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { LogoMark } from "@/components/Logo";
import {
  Columns,
  GroupedBars,
  IntervalDots,
  Legend,
  LineChart,
  PALETTE,
  StackedBars,
  type LineSeries,
} from "@/components/research/charts";
import {
  COVERAGE,
  HEAVY_RAIN_DECADES,
  INPUT_GROUPS,
  INPUT_SHARES,
  LEADS,
  REGION_GAINS,
  RETURN_LEVELS,
  SKILL,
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

const NAV = [
  ["skill", "Forecast skill"],
  ["where", "Where it helps"],
  ["bands", "Uncertainty"],
  ["trends", "Rain trends"],
  ["data", "Data & method"],
  ["limits", "Limits"],
] as const;

const GROUP_COLORS = ["#38bdf8", "#818cf8", "#fbbf24", "#34d399", "#94a3b8"];
const x = LEADS.map((l) => `Day ${l}`);

function Section({ id, kicker, title, children }: { id: string; kicker: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-20 border-t border-white/10 py-14 sm:py-20">
      <p className="text-[11px] font-medium uppercase tracking-[0.2em] text-sky-300">{kicker}</p>
      <h2 className="mt-3 max-w-3xl text-2xl font-semibold leading-tight tracking-tight text-white sm:text-[34px]">{title}</h2>
      <div className="mt-8">{children}</div>
    </section>
  );
}

function Prose({ children }: { children: ReactNode }) {
  return <div className="max-w-3xl space-y-4 text-[15.5px] leading-relaxed text-slate-300">{children}</div>;
}

function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`min-w-0 rounded-2xl border border-white/10 bg-white/[0.035] p-5 shadow-[0_1px_0_rgba(255,255,255,0.04)_inset] ${className}`}>
      {children}
    </div>
  );
}

function Figure({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <h3 className="text-[15px] font-semibold text-white">{title}</h3>
      <div className="mt-4">{children}</div>
      {note && <p className="mt-4 text-[13px] leading-relaxed text-slate-400">{note}</p>}
    </Card>
  );
}

function Callout({ tone = "info", title, children }: { tone?: "info" | "warn"; title: string; children: ReactNode }) {
  const c = tone === "warn" ? "border-amber-300/30 bg-amber-300/[0.07]" : "border-sky-300/25 bg-sky-300/[0.06]";
  const t = tone === "warn" ? "text-amber-200" : "text-sky-200";
  return (
    <div className={`rounded-2xl border p-5 ${c}`}>
      <p className={`text-[13px] font-semibold uppercase tracking-[0.14em] ${t}`}>{title}</p>
      <div className="mt-2 space-y-2 text-[14.5px] leading-relaxed text-slate-300">{children}</div>
    </div>
  );
}

function Stat({ value, unit, text }: { value: string; unit?: string; text: string }) {
  return (
    <Card className="flex flex-col justify-between">
      <p className="text-4xl font-semibold tracking-tight text-white">
        {value}
        {unit && <span className="ml-1 text-lg font-medium text-sky-300">{unit}</span>}
      </p>
      <p className="mt-3 text-[13.5px] leading-snug text-slate-400">{text}</p>
    </Card>
  );
}

function Step({ n, title, text }: { n: number; title: string; text: string }) {
  return (
    <li className="relative rounded-2xl border border-white/10 bg-white/[0.035] p-4">
      <span className="flex h-7 w-7 items-center justify-center rounded-full bg-sky-400/15 text-[13px] font-semibold text-sky-300">{n}</span>
      <p className="mt-3 text-[14px] font-semibold text-white">{title}</p>
      <p className="mt-1 text-[13px] leading-snug text-slate-400">{text}</p>
    </li>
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
    <div className="min-h-dvh bg-[#070d1a] text-slate-200">
      {/* top bar */}
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#070d1a]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-2.5 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5" aria-label="MeghDristi, back to the map">
            <LogoMark size={32} />
            <span className="text-[16px] font-semibold tracking-tight text-white">
              Megh<span className="text-sky-300">Dristi</span>
            </span>
          </Link>
          <nav aria-label="Sections" className="ml-4 hidden items-center gap-1 lg:flex">
            {NAV.map(([id, label]) => (
              <a key={id} href={`#${id}`} className="rounded-full px-3 py-1.5 text-[13px] text-slate-400 transition hover:bg-white/8 hover:text-white">
                {label}
              </a>
            ))}
          </nav>
          <Link
            href="/"
            className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-sky-400 px-4 py-1.5 text-[13px] font-semibold text-slate-950 transition hover:bg-sky-300"
          >
            Open the map <span aria-hidden="true">→</span>
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 sm:px-6">
        {/* hero */}
        <div className="relative pb-14 pt-14 sm:pb-20 sm:pt-24">
          <div aria-hidden="true" className="pointer-events-none absolute -top-10 right-0 h-[420px] w-[620px] rounded-full bg-[radial-gradient(circle,rgba(56,189,248,0.16),transparent_65%)]" />
          <p className="relative text-[11px] font-medium uppercase tracking-[0.2em] text-sky-300">Research · मेघदृष्टि</p>
          <h1 className="relative mt-4 max-w-4xl text-4xl font-semibold leading-[1.06] tracking-tight text-white sm:text-6xl">
            What the model learned, and what India&apos;s rain is doing
          </h1>
          <p className="relative mt-6 max-w-3xl text-lg leading-relaxed text-slate-300">
            MeghDristi takes the ECMWF weather forecast and corrects it with a machine-learning model that has learned, from a year of past forecasts set against IMD
            observations, how ECMWF is wrong over different terrain. This page shows how well that works, how honest its uncertainty bands are, and, as a separate result from
            the same data, how extreme rainfall has changed since 1951. Every number comes from a report generated by the project&apos;s code.
          </p>
          <div className="relative mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat value="25%" text="lower error in maximum temperature than raw ECMWF at day 3, at places the model was never trained on." />
            <Stat value="0.51" unit="vs 0.33" text="maximum-temperature skill at day 3: MeghDristi against ECMWF with a simple bias correction." />
            <Stat value="77–80%" text="of real values fall inside the 80% band after calibration, on days 1 to 7. Before it, 67–72%." />
            <Stat value="+18.6" unit="/ decade" text="days with 150 mm or more of rain, summed over central India, 1951–2025." />
          </div>
        </div>

        {/* 1: skill */}
        <Section id="skill" kicker="1 · Forecast skill" title="Better than raw ECMWF at every lead, and better than a bias-corrected one">
          <Prose>
            <p>
              The yardstick is the <strong className="font-semibold text-white">skill score</strong>: 1 is a perfect forecast, 0 is no better than
              the average for the date (climatology), and below 0 is worse than that. The truth is IMD&apos;s gridded observations.
            </p>
            <p>
              Raw ECMWF is not a fair opponent. Against IMD&apos;s grid it runs about 0.8 °C too cold by day and 0.7 °C too warm by night, so it scores
              below climatology. Subtracting each place&apos;s average error already fixes most of that, so{" "}
              <strong className="font-semibold text-white">bias-corrected ECMWF is the bar to beat</strong>.
            </p>
          </Prose>
          <div className="mt-8">
            <Legend items={seriesLegend} />
          </div>
          <div className="mt-5 grid gap-4 lg:grid-cols-3">
            <Figure title={SKILL.tmax.title}>
              <LineChart x={x} series={skillSeries("tmax")} yMin={-0.6} yMax={0.8} yTicks={[-0.6, -0.3, 0, 0.3, 0.6]} format={(v) => v.toFixed(1)} tipFormat={(v) => v.toFixed(2)} zeroLabel="climatology" label="Maximum temperature skill by lead" />
            </Figure>
            <Figure title={SKILL.tmin.title}>
              <LineChart x={x} series={skillSeries("tmin")} yMin={-0.6} yMax={0.8} yTicks={[-0.6, -0.3, 0, 0.3, 0.6]} format={(v) => v.toFixed(1)} tipFormat={(v) => v.toFixed(2)} zeroLabel="climatology" label="Minimum temperature skill by lead" />
            </Figure>
            <Figure title={SKILL.rain.title}>
              <LineChart x={x} series={skillSeries("rain")} yMin={-0.2} yMax={0.3} yTicks={[-0.2, -0.1, 0, 0.1, 0.2, 0.3]} format={(v) => v.toFixed(1)} tipFormat={(v) => v.toFixed(2)} zeroLabel="climatology" label="Rainfall skill by lead" />
            </Figure>
          </div>
          <p className="mt-4 max-w-4xl text-[13px] leading-relaxed text-slate-400">
            100 locations, August 2024 to July 2025 (the span of the ECMWF archive), scored on identical day-and-place pairs. Temperature is
            scored below 1,000 m only, because IMD&apos;s temperature grid is too smooth to be a fair truth in the mountains. Hover a point for its value.
          </p>
          <ul className="mt-8 grid gap-4 md:grid-cols-3">
            <li>
              <Card className="h-full">
                <p className="text-[13px] font-semibold text-sky-300">Temperature</p>
                <p className="mt-2 text-[14.5px] leading-relaxed text-slate-300">
                  At seen places the model scores 0.65 at day 1 and 0.32 at day 7 for maximum temperature, against 0.47 and 0.00 for bias-corrected ECMWF.
                  For minimum temperature it is 0.68 and 0.41 against 0.53 and 0.31.
                </p>
              </Card>
            </li>
            <li>
              <Card className="h-full">
                <p className="text-[13px] font-semibold text-violet-300">New places</p>
                <p className="mt-2 text-[14.5px] leading-relaxed text-slate-300">
                  Most of India has no forecast history, so the dashed purple line leaves a whole 10° by 10° block out of training. Maximum temperature
                  still beats bias correction at every lead. Minimum temperature beats it at day 1, ties at day 3 and falls behind from day 5.
                </p>
              </Card>
            </li>
            <li>
              <Card className="h-full">
                <p className="text-[13px] font-semibold text-emerald-300">Rain</p>
                <p className="mt-2 text-[14.5px] leading-relaxed text-slate-300">
                  Daily rain is the hard one: skill is 0.22 at day 1 and 0.07 at day 7. Raw ECMWF is no better than climatology from day 3, so the
                  correction matters most here, but the absolute skill stays modest.
                </p>
              </Card>
            </li>
          </ul>
        </Section>

        {/* 2: where it helps */}
        <Section id="where" kicker="2 · Where it helps" title="Largest gains on the coast, in the south and in the northeast">
          <Prose>
            <p>
              At places the model has never seen, it cuts the day-3 error of maximum temperature by 25% and of minimum temperature by 28%, with a
              smaller 9% for rain. The gain is not even across the country: it is largest where ECMWF&apos;s coarse grid misrepresents the land (the
              Western Ghats, the coast, the hills of the northeast) and smallest on the plains of the northwest and centre.
            </p>
          </Prose>
          <div className="mt-8 grid gap-4 lg:grid-cols-5">
            <div className="lg:col-span-3">
              <Figure
                title="Cut in forecast error against raw ECMWF, day 3, by region"
                note="Share by which the root-mean-square error is lower than raw ECMWF's, at 100 held-out locations (77 for temperature). Rain has few locations per region, so read its bars loosely."
              >
                <div className="mb-3">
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
              </Figure>
            </div>
            <div className="space-y-4 lg:col-span-2">
              <Callout title="What it changes">
                <p>
                  Below 500 m the model makes nights about 1 °C cooler than ECMWF. At 500–1,000 m it makes days about 2 °C warmer, which is
                  consistent with the height difference between a model grid cell and IMD&apos;s smoother grid.
                </p>
                <p>For rain it trims ECMWF&apos;s amounts between 200 and 2,000 m by 0.3 to 1.9 mm a day on average.</p>
              </Callout>
              <Callout tone="warn" title="Where it does not win">
                <p>
                  In the northwest, maximum temperature gains only 11%, and bias correction that uses a place&apos;s own history still scores higher
                  for minimum temperature overall (0.46 against 0.40 at day 3). New places do not have such a history, which is the case the model is built for.
                </p>
              </Callout>
            </div>
          </div>
          <div className="mt-6 overflow-hidden rounded-2xl border border-white/10 bg-white">
            <Image
              src="/research/explain_skill_map.png"
              alt="Three maps of India with a dot for each test location, coloured by how much the model reduces forecast error against raw ECMWF for maximum temperature, minimum temperature and rain at day 3"
              width={1870}
              height={715}
              sizes="(min-width: 1152px) 1100px, 100vw"
              className="h-auto w-full"
            />
          </div>
          <p className="mt-3 text-[13px] text-slate-400">Each dot is one held-out location, green where the model reduces error against raw ECMWF and red where it increases it.</p>

          <h3 className="mt-14 text-xl font-semibold text-white">What the model looks at</h3>
          <Prose>
            <p className="mt-3">
              The share of the model&apos;s decisions (mean absolute tree contribution, the quantity TreeSHAP reports) that comes from each group of inputs.
              The ECMWF forecast of the variable itself is the largest single input for temperature, but terrain and land cover together carry
              about 30% to 36%, which is what lets it work at places it has no history for. For rain, ECMWF&apos;s other variables, such as humidity and pressure, matter most.
            </p>
          </Prose>
          <div className="mt-6">
            <Figure title="Where the model's decisions come from, day 3" note="A guide to where the model looks, not a statement of cause: correlated inputs share credit, and the shares are measured on the training data.">
              <div className="mb-4">
                <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[13px] text-slate-300">
                  {INPUT_GROUPS.map((g, i) => (
                    <li key={g.key} className="flex items-center gap-2">
                      <span className="h-2.5 w-2.5 rounded-sm" style={{ background: GROUP_COLORS[i] }} />
                      {g.label}
                    </li>
                  ))}
                </ul>
              </div>
              <StackedBars
                label="Share of the model's decisions by input group, day 3"
                groups={INPUT_GROUPS.map((g) => g.label)}
                colors={GROUP_COLORS}
                rows={INPUT_SHARES.map((r) => ({ name: r.target, values: [...r.values] }))}
              />
            </Figure>
          </div>
        </Section>

        {/* 3: bands */}
        <Section id="bands" kicker="3 · Uncertainty" title="A band that is right as often as it says">
          <div className="grid gap-8 lg:grid-cols-2">
            <div className="space-y-6">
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
              <div className="grid grid-cols-2 gap-4">
                <Stat value="3.4–4.3" unit="°C" text="mean width of the calibrated 80% band for maximum temperature, days 1 to 7." />
                <Stat value="5.1" unit="°C" text="width of a band built from climatology alone. The model's band is 15–33% tighter at the same coverage." />
              </div>
            </div>
            <Figure
              title="Share of real values inside the 80% band, maximum temperature"
              note="Seen locations, 100 places, August 2024 to July 2025. The dashed line is the promise."
            >
              <div className="mb-3">
                <Legend
                  items={[
                    { label: "Calibrated", color: PALETTE.ml },
                    { label: "Before calibration", color: PALETTE.raw, dashed: true },
                    { label: "Target (80%)", color: "#e2e8f0", dashed: true },
                  ]}
                />
              </div>
              <LineChart
                label="Coverage of the 80% band, before and after calibration"
                x={x}
                yMin={60}
                yMax={85}
                yTicks={[60, 65, 70, 75, 80, 85]}
                format={(v) => `${v}%`}
                series={[
                  { key: "t", label: "Target", color: "#e2e8f0", values: [...COVERAGE.target], dashed: true, markers: false },
                  { key: "r", label: "Before calibration", color: PALETTE.raw, values: [...COVERAGE.raw], dashed: true },
                  { key: "c", label: "Calibrated", color: PALETTE.ml, values: [...COVERAGE.calibrated], bold: true },
                ]}
              />
            </Figure>
          </div>
        </Section>

        {/* 4: trends */}
        <Section id="trends" kicker="4 · Seventy-five years of rain" title="Seasonal totals barely move. The heavy tail does, in some regions.">
          <Prose>
            <p>
              The same IMD data, 1951 to 2025, can also say what has happened to rainfall. The tests allow for year-to-year memory in the series
              (Hamed and Rao&apos;s modified Mann-Kendall test), estimate the slope with Theil and Sen&apos;s method, and control the share of false
              discoveries across thousands of cells (Benjamini-Hochberg, 10%), so a map full of dots is not just noise.
            </p>
            <p>
              Monsoon totals change little in most regions, a few millimetres a decade. The northeast is the exception, drier by about 22 mm a decade, just short of significance. Days of very heavy rain are another story.
            </p>
          </Prose>

          <div className="mt-8 grid gap-4 lg:grid-cols-2">
            <Figure
              title="Central India: days with 150 mm or more, summed over the region"
              note="Box 18–28° N, 74.5–86.5° E, an approximation of the domain in Roxy et al. (2017). The trend is +18.6 days a decade (p < 0.001) with a change point in 1981. *2021 to 2025 only."
            >
              <Columns
                label="Days with at least 150 mm of rain per year in central India, by decade"
                items={HEAVY_RAIN_DECADES.map((d) => ({ label: d.label, value: d.value }))}
                yMax={380}
                marker={{ before: 3, text: "1981 change point" }}
              />
            </Figure>
            <Figure
              title="Has the 50-year one-day downpour got heavier?"
              note="Ratio of the 50-year return level of the wettest day of the year, 1991–2025 against 1951–1990, from a pooled extreme-value fit; bars are 95% intervals. Blue means heavier, orange lighter."
            >
              <IntervalDots
                label="Ratio of 50-year one-day rainfall return levels, recent against earlier period, by region"
                min={0.82}
                max={1.28}
                rows={RETURN_LEVELS.map((r) => ({ name: r.region, ratio: r.ratio, lo: r.lo, hi: r.hi }))}
              />
            </Figure>
          </div>

          <div className="mt-4 overflow-hidden rounded-2xl border border-white/10 bg-white">
            <Image
              src="/research/trends_imd_rain_maps.png"
              alt="Six maps of India showing the trend per decade in annual rainfall, monsoon rainfall, the wettest day of the year, days above the 95th percentile, days above the 99th percentile and rain per wet day, with dots where the trend stays significant after correcting for multiple tests"
              width={1760}
              height={1210}
              sizes="(min-width: 1152px) 1100px, 100vw"
              className="h-auto w-full"
            />
          </div>
          <p className="mt-3 text-[13px] text-slate-400">
            Trend per decade for each 0.25° cell. Blue is wetter (more, or heavier), red drier. Dots mark cells that stay significant after the false-discovery correction.
          </p>

          <div className="mt-8 grid gap-4 md:grid-cols-3">
            <Stat value="+0.076" unit="°C / decade" text="rise in India's mean maximum temperature below 1,000 m, 1951–2025 (p < 0.001); +0.071 for minimum." />
            <Stat value="1998–99" text="the years in which a step is detected in temperature (about +0.35 °C for maximum, +0.40 °C for minimum)." />
            <Stat value="25%" text="of cells show a significant change in rain per wet day (FDR 10%), the most of any index; days above the 99th percentile: 3%." />
          </div>

          <div className="mt-6">
            <Callout tone="warn" title="Read with care">
              <p>
                Grids built from a changing station network can show steps that are not weather. The central-India change point of 1981 and the
                temperature steps of 1998–99 have not been separated from changes in the observing system, and the ERA5 cross-check for rain is still to do.
                The numbers here are what IMD&apos;s product says, not a finished attribution.
              </p>
            </Callout>
          </div>
        </Section>

        {/* 5: data */}
        <Section id="data" kicker="5 · Data and method" title="How the numbers were kept honest">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <Card>
              <p className="text-[13px] font-semibold text-sky-300">No peeking</p>
              <p className="mt-2 text-[14px] leading-relaxed text-slate-300">
                Statistical baselines train on 1981–2018, tune on 2019–2021 and are scored on 2022–2025. Forecast tests roll month by month with a 7-day gap, and a
                model may only read observations up to the day before it issues the forecast.
              </p>
            </Card>
            <Card>
              <p className="text-[13px] font-semibold text-sky-300">New places</p>
              <p className="mt-2 text-[14px] leading-relaxed text-slate-300">
                To test places with no history, a whole 10° by 10° block around each test location is removed from training, so neighbours cannot leak the answer.
              </p>
            </Card>
            <Card>
              <p className="text-[13px] font-semibold text-sky-300">Gaps in the rain grid</p>
              <p className="mt-2 text-[14px] leading-relaxed text-slate-300">
                130 cells have whole years of exactly 0 mm, which no real place gets. Those 2,124 cell-years are treated as missing, not as dry. Another
                855 cell-days above 400 mm are flagged for review, not deleted.
              </p>
            </Card>
            <Card>
              <p className="text-[13px] font-semibold text-sky-300">Mountains</p>
              <p className="mt-2 text-[14px] leading-relaxed text-slate-300">
                IMD&apos;s 1° temperature differs from ERA5 by about 5 °C at 1,000–2,500 m, so the site shows no MeghDristi temperature above 1,000 m
                (raw ECMWF is still available there).
              </p>
            </Card>
          </div>

          <h3 className="mt-14 text-xl font-semibold text-white">From forecast to map</h3>
          <ol className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Step n={1} title="ECMWF forecast" text="The latest IFS forecast for seven days, fetched through Open-Meteo." />
            <Step n={2} title="Add the land" text="Terrain, land cover and each cell's local climate and season." />
            <Step n={3} title="Correct with LightGBM" text="Quantile models give the low, middle and high value for each cell and day." />
            <Step n={4} title="Calibrate" text="Bands are widened so they hold as often as they claim." />
            <Step n={5} title="Publish" text="Each issue is stored in a database and drawn on the map." />
          </ol>
        </Section>

        {/* 6: limits */}
        <Section id="limits" kicker="6 · Limits" title="What this does not show yet">
          <ul className="grid max-w-5xl gap-3 text-[14.5px] leading-relaxed text-slate-300 md:grid-cols-2">
            {[
              "The forecast archive is short: 12 months and 100 places, with one monsoon. The new-place test uses 77 places for temperature, six each in the northeast and the Gangetic plain, and no confidence intervals yet on the regional bars.",
              "Everything above is point forecasts scored on daily values. Heavy-rain events and extremes are not yet judged with their own scores, and a squared-error score flatters cautious forecasts.",
              "Humidity, wind and pressure on the map are raw ECMWF: not yet corrected, and not yet scored against observations.",
              "The model's settings were fixed in advance and never tuned, so these numbers are a floor, not a ceiling.",
              "IMD's grid is the truth throughout. Where it is smoother than reality (mountains, coasts), a better forecast can score worse.",
              "This is a research product. It is not an official warning or advisory: for those, see the India Meteorological Department.",
            ].map((t) => (
              <li key={t} className="flex gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                <span aria-hidden="true" className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-sky-400" />
                {t}
              </li>
            ))}
          </ul>
        </Section>

        {/* credits + CTA */}
        <footer className="border-t border-white/10 pb-16 pt-10">
          <div className="flex flex-col gap-8 md:flex-row md:items-start md:justify-between">
            <div className="max-w-2xl text-[13px] leading-relaxed text-slate-400">
              <p className="font-semibold text-slate-300">Data and credits</p>
              <p className="mt-2">
                Observations: IMD gridded rainfall and temperature. Forecasts: ECMWF IFS, via Open-Meteo (CC BY 4.0, non-commercial use). Reanalysis: ERA5
                and ERA5-Land from Copernicus. Boundaries: DataMeet community data, not an official Survey of India map. Place names: GeoNames (CC BY 4.0).
                Terrain and land cover from public Google Earth Engine datasets.
              </p>
            </div>
            <Link
              href="/"
              className="inline-flex shrink-0 items-center gap-2 self-start rounded-full bg-sky-400 px-6 py-3 text-[15px] font-semibold text-slate-950 transition hover:bg-sky-300"
            >
              Open the forecast map <span aria-hidden="true">→</span>
            </Link>
          </div>
        </footer>
      </main>
    </div>
  );
}
