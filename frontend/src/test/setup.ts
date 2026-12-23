import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { language, sidebar, theme } from "@/lib/preferences";
import { setScreen } from "./screen";

// jsdom draws nothing, so it lacks what Radix and cmdk use for positions and scrolling.
class NoResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", NoResizeObserver);
Element.prototype.scrollIntoView = () => {};
Element.prototype.hasPointerCapture = () => false;
Element.prototype.releasePointerCapture = () => {};
window.scrollTo = () => {};

setScreen({});

beforeEach(() => {
  setScreen({});
});

afterEach(() => {
  cleanup();
  theme.set("system");
  language.set("en");
  sidebar.set("open");
  localStorage.clear();
});
