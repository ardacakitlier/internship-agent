import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "./ui/button";

/** What to type in the terminal. This page only looks, so it never runs anything itself. */
export function Command({ children: command }: { children: string }) {
  const { t } = useTranslation();
  const [isCopied, setIsCopied] = useState(false);

  useEffect(() => {
    if (!isCopied) return;
    const timer = setTimeout(() => {
      setIsCopied(false);
    }, 2000);
    return () => {
      clearTimeout(timer);
    };
  }, [isCopied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setIsCopied(true);
    } catch {
      // The browser may refuse. The command stays on the page and can be marked by hand.
    }
  }

  const Icon = isCopied ? Check : Copy;
  return (
    <div className="flex items-center gap-2 rounded-md border bg-background pl-3">
      <code className="min-w-0 grow py-1.5 font-mono text-sm wrap-anywhere">{command}</code>
      <Button
        variant="ghost"
        size="icon"
        aria-label={t("command.copy", { command })}
        onClick={() => void copy()}
      >
        <Icon aria-hidden className={isCopied ? "text-success" : undefined} />
      </Button>
      <span aria-live="polite" className="sr-only">
        {isCopied && t("command.copied")}
      </span>
    </div>
  );
}
