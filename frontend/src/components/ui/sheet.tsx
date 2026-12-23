import { X } from "lucide-react";
import { Dialog } from "radix-ui";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/cn";
import { useReturnFocus } from "@/lib/use-return-focus";
import { Button } from "./button";

export const overlayStyles =
  "fixed inset-0 z-40 bg-black/50 data-[state=closed]:animate-fade-out data-[state=open]:animate-fade-in";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  side: "left" | "right";
  /** For screen readers. The visible heading is part of the content. */
  title: string;
  className?: string;
  children: ReactNode;
}

/** Slides in from the side. Keeps the keyboard focus inside and closes with Escape. */
export function Sheet({ isOpen, onClose, side, title, className, children }: Props) {
  const { t } = useTranslation();
  const { remember, onCloseAutoFocus } = useReturnFocus();
  return (
    <Dialog.Root
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className={overlayStyles} />
        <Dialog.Content
          aria-describedby={undefined}
          // Starts at the content. Otherwise the close button would be read and marked first.
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            remember();
            (event.currentTarget as HTMLElement).focus();
          }}
          onCloseAutoFocus={onCloseAutoFocus}
          className={cn(
            "fixed inset-y-0 z-50 flex flex-col bg-card shadow-overlay outline-none",
            side === "right" &&
              "right-0 border-l data-[state=closed]:animate-slide-out data-[state=open]:animate-slide-in",
            side === "left" &&
              "left-0 border-r data-[state=closed]:animate-slide-out-left data-[state=open]:animate-slide-in-left",
            className,
          )}
        >
          <Dialog.Title className="sr-only">{title}</Dialog.Title>
          {children}
          <Dialog.Close asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("common.close")}
              className="absolute top-3 right-3"
            >
              <X aria-hidden />
            </Button>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
