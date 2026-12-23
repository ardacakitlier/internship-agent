import { useRef } from "react";

/**
 * Gives the keyboard focus back to the element that had it before a dialog opened.
 *
 * Radix does this for a dialog with its own trigger button. These open from a link or a shortcut.
 */
export function useReturnFocus() {
  const previous = useRef<HTMLElement | null>(null);
  return {
    remember: () => {
      previous.current = document.activeElement as HTMLElement | null;
    },
    onCloseAutoFocus: (event: Event) => {
      event.preventDefault();
      if (previous.current?.isConnected) previous.current.focus({ preventScroll: true });
    },
  };
}
