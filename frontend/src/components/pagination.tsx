import { ChevronLeft, ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useFormat } from "@/lib/format";
import { Button } from "./ui/button";

interface Props {
  page: number;
  pages: number;
  onChange: (page: number) => void;
}

export function Pagination({ page, pages, onChange }: Props) {
  const { t } = useTranslation();
  const format = useFormat();
  if (pages < 2) return null;
  return (
    <nav
      aria-label={t("common.pagination")}
      className="flex items-center justify-between gap-4 px-4 py-3"
    >
      <p className="text-sm text-muted" aria-live="polite">
        {t("common.pageOf", { page: format.number(page), pages: format.number(pages) })}
      </p>
      <div className="flex gap-2">
        <Button
          disabled={page <= 1}
          onClick={() => {
            onChange(page - 1);
          }}
        >
          <ChevronLeft aria-hidden />
          {t("common.previous")}
        </Button>
        <Button
          disabled={page >= pages}
          onClick={() => {
            onChange(page + 1);
          }}
        >
          {t("common.next")}
          <ChevronRight aria-hidden />
        </Button>
      </div>
    </nav>
  );
}
