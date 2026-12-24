import { ChartColumn, Table2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Rectangle, Tooltip, XAxis, YAxis } from "recharts";
import { useFormat } from "@/lib/format";
import { Panel } from "./panel";
import { Button } from "./ui/button";

interface Series {
  key: string;
  label: string;
  /** A CSS colour. The pairs in index.css were checked for colour blindness. */
  color: string;
}

/** A day, or the first day of a longer time. */
export type Day = { day: string } & Record<string, number | string | null>;

interface ChartProps {
  data: Day[];
  /** From the bottom to the top. */
  series: Series[];
  height?: number;
  /** Below the bars. */
  short?: (day: string) => string;
  /** Above the numbers of one bar. */
  long?: (day: Day) => string;
  value?: (value: number) => string;
  /** The number above a bar, where the bar alone would not tell all of it. */
  exact?: (day: Day) => string;
  /** The newest bar is lighter, because its time is not over yet. */
  isLastOpen?: boolean;
}

interface BarShape {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  payload?: Day;
}

/** Rounded only at the end of the data, with a gap between two parts of the same bar. */
function drawPart(series: Series[], index: number, openDay?: string) {
  return function Part({ x = 0, y = 0, width = 0, height = 0, payload }: BarShape) {
    if (height <= 0) return <g />;
    const isTop = series.slice(index + 1).every(({ key }) => !payload?.[key]);
    const gap = index > 0 && height > 3 && series.slice(0, index).some(({ key }) => payload?.[key]);
    return (
      <Rectangle
        x={x}
        y={y}
        width={width}
        height={gap ? height - 2 : height}
        radius={isTop ? [Math.min(3, height), Math.min(3, height), 0, 0] : 0}
        fill={series[index]?.color}
        {...(payload?.day === openDay && { fillOpacity: 0.3, stroke: series[index]?.color })}
      />
    );
  };
}

function Swatch({ color }: { color: string }) {
  return (
    <span aria-hidden className="size-2.5 shrink-0 rounded-xs" style={{ background: color }} />
  );
}

export function TimeBars({ data, series, height = 200, isLastOpen, ...texts }: ChartProps) {
  const format = useFormat();
  const {
    short = format.day,
    long = ({ day }: Day) => format.longDay(day),
    value = format.number,
    exact,
  } = texts;
  const openDay = isLastOpen ? data.at(-1)?.day : undefined;
  return (
    <>
      {series.length > 1 && (
        <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1">
          {series.map(({ key, label, color }) => (
            <li key={key} className="flex items-center gap-2 text-sm text-muted">
              <Swatch color={color} />
              {label}
            </li>
          ))}
        </ul>
      )}
      <BarChart
        responsive
        data={data}
        style={{ width: "100%", height }}
        margin={{ top: 8, right: 20, bottom: 0, left: 0 }}
        barCategoryGap="24%"
      >
        <CartesianGrid vertical={false} stroke="var(--border)" />
        <XAxis
          dataKey="day"
          tickFormatter={short}
          tickLine={false}
          axisLine={{ stroke: "var(--border-strong)" }}
          tick={{ fill: "var(--muted)", fontSize: 12 }}
          minTickGap={28}
          tickMargin={8}
        />
        <YAxis
          width={42}
          allowDecimals={value !== format.number}
          tickFormatter={value === format.number ? format.compact : value}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "var(--muted)", fontSize: 12 }}
          tickCount={4}
        />
        <Tooltip
          cursor={{ fill: "var(--hover)" }}
          isAnimationActive={false}
          filterNull={false} // An unknown number is said, not skipped.
          content={({ active, payload }) => {
            const day = payload[0]?.payload as Day | undefined;
            if (!active || !day) return null;
            return (
              <div className="rounded-md border bg-overlay px-3 py-2 text-xs shadow-overlay">
                <p className="mb-1 text-muted">{long(day)}</p>
                {[...series].reverse().map(({ key, label, color }) => (
                  <p key={key} className="flex items-center gap-2 py-0.5">
                    <Swatch color={color} />
                    {label}
                    <span className="ml-auto pl-4 font-mono font-medium">
                      {exact ? exact(day) : value(Number(day[key]))}
                    </span>
                  </p>
                ))}
              </div>
            );
          }}
        />
        {series.map(({ key, label, color }, index) => (
          <Bar
            key={key}
            dataKey={key}
            name={label}
            stackId="day"
            fill={color}
            maxBarSize={28}
            isAnimationActive={false}
            shape={drawPart(series, index, openDay)}
          />
        ))}
      </BarChart>
    </>
  );
}

export interface Column {
  label: string;
  value: (day: Day) => string;
}

interface PanelProps {
  title: string;
  hint?: string;
  /** For reading exact numbers, and for everyone who cannot see the bars. */
  columns: Column[];
  data: Day[];
  /** What one row stands for, when it is not a day. */
  unit?: string;
  short?: (day: string) => string;
  /** What to show, for the chart and for the table. */
  controls?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function ChartPanel({
  title,
  hint,
  columns,
  data,
  className,
  children,
  ...more
}: PanelProps) {
  const { t } = useTranslation();
  const format = useFormat();
  const { unit = t("common.day"), short = format.day, controls } = more;
  const [wantsTable, setWantsTable] = useState(false);
  const isTable = wantsTable && data.length > 0; // Without data, there is no button to go back.
  const toggle = isTable ? t("common.showChart") : t("common.showTable");
  return (
    <Panel
      title={title}
      hint={hint}
      className={className}
      action={
        data.length > 0 && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={`${title}: ${toggle}`}
            title={toggle}
            onClick={() => {
              setWantsTable(!isTable);
            }}
          >
            {isTable ? <ChartColumn aria-hidden /> : <Table2 aria-hidden />}
          </Button>
        )
      }
    >
      {controls && <div className="border-b px-4 py-3">{controls}</div>}
      {isTable ? (
        <div className="max-h-72 overflow-auto" tabIndex={0} role="group" aria-label={title}>
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-card text-left text-muted">
              <tr>
                <th scope="col" className="px-4 py-2 font-normal">
                  {unit}
                </th>
                {columns.map(({ label }) => (
                  <th key={label} scope="col" className="px-4 py-2 text-right font-normal">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y border-t">
              {[...data].reverse().map((day) => (
                <tr key={day.day}>
                  <th scope="row" className="px-4 py-1.5 text-left font-normal whitespace-nowrap">
                    {short(day.day)}
                  </th>
                  {columns.map(({ label, value }) => (
                    <td key={label} className="px-4 py-1.5 text-right font-mono">
                      {value(day)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="p-4">{children}</div>
      )}
    </Panel>
  );
}
