import { Monitor, Moon, Sun } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Segmented } from "@/components/ui/segmented";
import { LANGUAGE_NAMES } from "@/i18n";
import { language, theme, usePreference } from "@/lib/preferences";

const THEME_ICONS = { light: <Sun />, dark: <Moon />, system: <Monitor /> };

interface Props {
  isVertical?: boolean;
  /** Icons and codes instead of words. */
  isShort?: boolean;
  className?: string;
}

export function ThemeSwitcher({ isShort = false, ...props }: Props) {
  const { t } = useTranslation();
  const [value, setValue] = usePreference(theme);
  return (
    <Segmented
      label={t("theme.label")}
      value={value}
      onChange={setValue}
      choices={theme.values.map((one) => ({
        value: one,
        label: t(`theme.${one}`),
        ...(isShort ? { icon: THEME_ICONS[one] } : {}),
      }))}
      {...props}
    />
  );
}

export function LanguageSwitcher({ isShort = false, ...props }: Props) {
  const { t } = useTranslation();
  const [value, setValue] = usePreference(language);
  return (
    <Segmented
      label={t("language.label")}
      value={value}
      onChange={setValue}
      choices={language.values.map((one) => ({
        value: one,
        label: LANGUAGE_NAMES[one],
        ...(isShort ? { icon: one.toUpperCase() } : {}),
      }))}
      {...props}
    />
  );
}
