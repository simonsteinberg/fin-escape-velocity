/* Browser behaviour of the page frame: section rail and chart colors.
 *
 * Everything here reacts to what only the browser knows (scroll
 * position, window size, the scheme "auto" resolves to), so it runs
 * without a server round trip. Listeners sit on the document, because
 * NiceGUI mounts the page after this script has run. */
(() => {
  const body = () => document.body;
  const links = () => [...document.querySelectorAll(".fev-rail a")];
  const sectionOf = (link) =>
    document.getElementById(link.getAttribute("href").slice(1));

  /* ---------- Section rail ---------- */
  const mark = (current) => {
    for (const link of links()) {
      if (link === current) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
  };

  // A clicked section stays marked until the reader scrolls: a short
  // last section can never reach the top of its frame.
  let pinned = false;
  for (const type of ["wheel", "touchmove", "pointerdown", "keydown"]) {
    document.addEventListener(type, () => { pinned = false; },
      { capture: true, passive: true });
  }
  const markByScroll = (frame) => {
    const inside = links().filter((link) => frame.contains(sectionOf(link)));
    if (pinned || !inside.length) return;
    const line = frame.getBoundingClientRect().top + frame.clientHeight / 4;
    const passed = inside.filter(
      (link) => sectionOf(link).getBoundingClientRect().top <= line);
    mark(passed.at(-1) ?? inside[0]);
  };
  let pending = false;
  document.addEventListener("scroll", (event) => {
    const frame = event.target;
    if (pending || !frame.matches?.(".fev-frame, .fev-lab")) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      markByScroll(frame);
    });
  }, { capture: true, passive: true });

  // The rail is a drawer on narrow windows (see theme.css).
  const setOpen = (open) => {
    if (open) body().dataset.rail = "open";
    else delete body().dataset.rail;
    document.querySelector(".fev-menu")
      ?.setAttribute("aria-expanded", String(open));
    if (open) {
      (links().find((link) => link.hasAttribute("aria-current")) ?? links()[0])
        .focus();
    }
  };
  const isOpen = () => body().dataset.rail === "open";

  document.addEventListener("click", (event) => {
    if (event.target.closest(".fev-menu")) {
      setOpen(!isOpen());
      return;
    }
    const link = event.target.closest(".fev-rail a");
    if (link) {
      event.preventDefault(); // keep the URL free of section hashes
      const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const section = sectionOf(link);
      section.scrollIntoView({ behavior: reduce ? "auto" : "smooth" });
      // Like a native anchor jump: Tab continues inside the section.
      section.tabIndex = -1;
      section.focus({ preventScroll: true });
      mark(link);
      pinned = true;
    }
    if (link || !event.target.closest(".fev-rail")) setOpen(false);
  });
  // Tabbing out of the drawer closes it, so focus is never hidden behind it.
  document.addEventListener("focusin", (event) => {
    if (isOpen() && !event.target.closest(".fev-rail, .fev-menu")) {
      setOpen(false);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !isOpen()) return;
    setOpen(false);
    document.querySelector(".fev-menu")?.focus();
  });

  /* ---------- Chart colors ---------- */
  // ECharts paints on a canvas and cannot read CSS variables, so its
  // theme is built from the tokens of the active scheme.
  const chartTheme = () => {
    const style = getComputedStyle(body());
    const token = (name) => style.getPropertyValue(name).trim();
    const axis = {
      axisLine: { lineStyle: { color: token("--axis") } },
      axisTick: { lineStyle: { color: token("--axis") } },
      axisLabel: { color: token("--ink-muted") },
      splitLine: { lineStyle: { color: token("--gridline") } },
    };
    return {
      color: [1, 2, 3, 4, 5, 6, 7, 8].map((n) => token(`--series-${n}`)),
      textStyle: { fontFamily: token("--font-sans") },
      legend: {
        textStyle: { color: token("--ink-soft") },
        inactiveColor: token("--axis"),
      },
      tooltip: {
        backgroundColor: token("--surface-raised"),
        borderColor: token("--border-strong"),
        textStyle: { color: token("--ink-soft") },
        axisPointer: { lineStyle: { color: token("--ink-muted") } },
      },
      categoryAxis: axis,
      valueAxis: axis,
      logAxis: axis,
    };
  };
  const themeChart = () => {
    const element = document.querySelector(".fev-chart");
    const chart = element && getElement(element)?.chart;
    if (!chart) return false;
    // setTheme() shows every series again; keep the ones the user hid.
    const selected = chart.getOption().legend[0].selected;
    chart.setTheme(chartTheme());
    chart.setOption({ legend: { selected } });
    return true;
  };

  document.addEventListener("DOMContentLoaded", () => {
    const whenMounted = () => {
      if (themeChart()) mark(links()[0]);
      else requestAnimationFrame(whenMounted);
    };
    whenMounted();
    // Quasar switches this class for the toggle and for OS changes.
    let dark = null;
    new MutationObserver(() => {
      const now = body().classList.contains("body--dark");
      if (now !== dark) themeChart();
      dark = now;
    }).observe(body(), { attributeFilter: ["class"] });
  });
})();
