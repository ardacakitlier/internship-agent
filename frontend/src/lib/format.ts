import { useMemo } from "react";
import { useTranslation } from "react-i18next";

const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export type Weekday = (typeof WEEKDAYS)[number];

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["day", 86_400],
  ["hour", 3_600],
  ["minute", 60],
];

export function createFormat(locale: string) {
  const number = new Intl.NumberFormat(locale);
  const compact = new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 1 });
  const day = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "UTC" });
  const longDay = new Intl.DateTimeFormat(locale, { dateStyle: "full", timeZone: "UTC" });
  const weekDay = new Intl.DateTimeFormat(locale, {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  const month = new Intl.DateTimeFormat(locale, { month: "short", timeZone: "UTC" });
  const longMonth = new Intl.DateTimeFormat(locale, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
  const percent = new Intl.NumberFormat(locale, { style: "percent" });
  const range = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" });
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" });
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  const dateTime = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  const time = new Intl.DateTimeFormat(locale, { timeStyle: "short" });
  const relative = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const languages = new Intl.DisplayNames([locale], { type: "language" });

  return {
    number: (value: number) => number.format(value),
    compact: (value: number) => (value < 10_000 ? number : compact).format(value),
    /** From 67. The API works the shares out. */
    percent: (value: number) => percent.format(value / 100),
    /** Estimates are often far below one cent, so those keep two digits that matter. */
    usd: (value: number) =>
      new Intl.NumberFormat(locale, {
        style: "currency",
        currency: "USD",
        ...(value > 0 && value < 1
          ? { minimumSignificantDigits: 2, maximumSignificantDigits: 2 }
          : {}),
      }).format(value),
    /** For '2026-12-23' without a time. Read as UTC, so that no time zone can move the day. */
    day: (iso: string) => day.format(new Date(`${iso}T00:00:00Z`)),
    longDay: (iso: string) => longDay.format(new Date(`${iso}T00:00:00Z`)),
    /** 'Thu, 24 Dec' */
    weekDay: (iso: string) => weekDay.format(new Date(`${iso}T00:00:00Z`)),
    month: (iso: string) => month.format(new Date(`${iso}T00:00:00Z`)),
    longMonth: (iso: string) => longMonth.format(new Date(`${iso}T00:00:00Z`)),
    dayRange: (from: string, to: string) =>
      range.formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`)),
    // 5 January 2026 is a Monday.
    weekday: (day: Weekday) => weekday.format(Date.UTC(2026, 0, 5 + WEEKDAYS.indexOf(day))),
    date: (iso: string) => date.format(new Date(iso)),
    dateTime: (iso: string) => dateTime.format(new Date(iso)),
    time: (iso: string) => time.format(new Date(iso)),
    relative: (iso: string, now = Date.now()) => {
      const seconds = (new Date(iso).getTime() - now) / 1000;
      const [unit, size] = UNITS.find(([, length]) => Math.abs(seconds) >= length) ?? [
        "minute",
        60,
      ];
      return relative.format(Math.round(seconds / size), unit);
    },
    language: (code: string) => {
      const name = languages.of(code) ?? code.toUpperCase();
      return name.charAt(0).toLocaleUpperCase(locale) + name.slice(1);
    },
  };
}

export type Format = ReturnType<typeof createFormat>;

export function useFormat(): Format {
  const { i18n } = useTranslation();
  return useMemo(() => createFormat(i18n.language), [i18n.language]);
}
