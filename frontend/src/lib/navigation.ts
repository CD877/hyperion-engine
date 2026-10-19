// Single seam for full-page navigation so components stay testable without jsdom navigation.
export function navigateTo(url: string): void {
  window.location.assign(url);
}
