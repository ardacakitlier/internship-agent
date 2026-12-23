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

export type Day = { day: string } & Record<string, number | string>;

interface ChartProps {
  data: Day[];
  /** From the bottom to the top. */
  series: Series[];
  height?: number;
}

interface BarShape {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  payload?: Day;
}

/** Rounded only at the end of the data, with a gap between two parts of the same bar. */
function drawPart(series: Series[], index: number) {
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
      />
    );
  };
}

function Swatch({ color }: { color: string }) {
  return (
    <span aria-hidden className="size-2.5 shrink-0 rounded-xs" style={{ background: color }} />
  );
}

export function DailyBars({ data, series, height = 200 }: ChartProps) {
  const format = useFormat();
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
          tickFormatter={format.day}
          tickLine={false}
          axisLine={{ stroke: "var(--border-strong)" }}
          tick={{ fill: "var(--muted)", fontSize: 12 }}
          minTickGap={28}
          tickMargin={8}
        />
        <YAxis
          width={42}
          allowDecimals={false}
          tickFormatter={format.compact}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "var(--muted)", fontSize: 12 }}
          tickCount={4}
        />
        <Tooltip
          cursor={{ fill: "var(--hover)" }}
          isAnimationActive={false}
          content={({ active, payload }) => {
            const day = payload[0]?.payload as Day | undefined;
            if (!active || !day) return null;
            return (
              <div className="rounded-md border bg-overlay px-3 py-2 text-xs shadow-overlay">
                <p className="mb-1 text-muted">{format.longDay(day.day)}</p>
                {[...series].reverse().map(({ key, label, color }) => (
                  <p key={key} className="flex items-center gap-2 py-0.5">
                    <Swatch color={color} />
                    {label}
                    <span className="ml-auto pl-4 font-mono font-medium">
                      {format.number(Number(day[key]))}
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
            shape={drawPart(series, index)}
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
  className?: string;
  children: ReactNode;
}

export function ChartPanel({ title, hint, columns, data, className, children }: PanelProps) {
  const { t } = useTranslation();
  const format = useFormat();
  const [isTable, setIsTable] = useState(false);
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
              setIsTable(!isTable);
            }}
          >
            {isTable ? <ChartColumn aria-hidden /> : <Table2 aria-hidden />}
          </Button>
        )
      }
    >
      {isTable ? (
        <div className="max-h-72 overflow-auto" tabIndex={0} role="group" aria-label={title}>
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-card text-left text-muted">
              <tr>
                <th scope="col" className="px-4 py-2 font-normal">
                  {t("common.day")}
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
                    {format.day(day.day)}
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
