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

  // Control points of the curve ECharts draws for a smoothed line (its
  // line/poly.ts with smooth = 0.5), so that an edge of the range lies
  // exactly on the total line where both have the same values.
  const curve = (points) => {
    const clamp = (value, a, b) =>
      Math.max(Math.min(value, Math.max(a, b)), Math.min(a, b));
    const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    const knots = [];
    for (const point of points) {
      if (!knots.length || distance(knots.at(-1), point) ** 2 >= 0.5) {
        knots.push(point);
      }
    }
    let leave = knots[0];
    return knots.slice(1).map((knot, i) => {
      const before = knots[i];
      const after = knots[i + 2];
      const segment = { from: before, leave, arrive: knot, to: knot };
      if (after) {
        const back = distance(before, knot);
        const ahead = distance(knot, after);
        segment.arrive = knot.map((at, axis) => {
          const pull =
            (after[axis] - before[axis]) * 0.5 * (ahead / (ahead + back));
          const next = clamp(at + pull, at, after[axis]);
          return clamp(at - ((next - at) * back) / ahead, at, before[axis]);
        });
        leave = knot.map((at, axis) =>
          at + ((at - segment.arrive[axis]) * ahead) / back);
      }
      return segment;
    });
  };
  // Draws the scenario area of the total (see add_scenario_band in
  // ui_view.py): one shape through all rows of [x, lower, upper], in the
  // series color.
  window.fevRenderRange = (params, api) => {
    if (params.dataIndexInside !== 0) return null;
    const edge = (dimension) => curve(
      Array.from({ length: params.dataInsideLength }, (_, row) =>
        api.coord([api.value(0, row), api.value(dimension, row)])));
    const lower = edge(1);
    const upper = edge(2);
    if (!lower.length || !upper.length) return null;
    const along = upper.map((s) => `C${[s.leave, s.arrive, s.to]}`);
    const back = lower.reverse().map((s) => `C${[s.arrive, s.leave, s.from]}`);
    const pathData =
      `M${upper[0].from}${along.join("")}L${lower[0].to}${back.join("")}Z`;
    return {
      type: "path",
      shape: { pathData },
      style: { fill: api.visual("color"), opacity: 0.22 },
    };
  };

  // Tooltip of the living-costs chart: only the sources that pay in that
  // year, from the top of the bar down, below the target. Built from text
  // nodes, because the currency is typed in by the user.
  window.fevSourceTooltip = (titles, currency) => (params) => {
    const node = (className, text = "") => {
      const element = document.createElement("div");
      element.className = className;
      element.textContent = text;
      return element;
    };
    const tip = node("fev-tip");
    tip.append(node("fev-heading", titles[params[0].dataIndex]));
    for (const entry of [...params].reverse()) {
      if (entry.value == null) continue;
      const row = node("fev-tip-row");
      const mark = node("fev-tip-mark");
      mark.style.background = entry.color;
      const amount = `${entry.value.toLocaleString("en-US")} ${currency}`;
      row.append(mark, node("", entry.seriesName), node("", amount));
      tip.append(row);
    }
    return tip;
  };

  // A series with a "colorToken" always has the color of that token, whatever
  // other series there are (see funding_chart_options in ui_cashflow.py).
  const withTokenColors = (option) => {
    if (!option.series?.some((series) => series.colorToken)) return option;
    const style = getComputedStyle(body());
    const token = (name) => style.getPropertyValue(name).trim();
    const series = option.series.map((one) => one.colorToken
      ? {
        ...one,
        itemStyle: {
          ...one.itemStyle,
          color: token(one.colorToken),
          borderColor: token("--surface-raised"),
        },
        ...(one.type === "line" && {
          lineStyle: { ...one.lineStyle, color: token(one.colorToken) },
        }),
      }
      : one);
    return { ...option, series };
  };

  // NiceGUI replaces the whole option when the number of series changes and
  // merges it by position otherwise. Replace it for any other change of the
  // series, too, and keep the series hidden that the user hid.
  const keepHiddenSeries = (chart) => {
    const shape = (series) => series.map((s) => `${s.type} ${s.name}`).join();
    const setOption = chart.setOption.bind(chart);
    chart.setOption = (plain, settings) => {
      const option = withTokenColors(plain);
      const old = chart.getOption();
      if (!option.series || shape(option.series) === shape(old.series)) {
        return setOption(option, settings);
      }
      const { selected } = old.legend[0];
      const legend = { ...option.legend, selected };
      return setOption({ ...option, legend }, { notMerge: true });
    };
  };
  const themeChart = (element) => {
    const chart = getElement(element)?.chart;
    if (!chart) return false;
    if (!Object.hasOwn(chart, "setOption")) keepHiddenSeries(chart);
    // setTheme() shows every series again; keep the ones the user hid.
    const selected = chart.getOption().legend[0].selected;
    chart.setTheme(chartTheme());
    const { series } = chart.getOption();
    const hasTokens = series?.some((one) => one.colorToken);
    chart.setOption({ legend: { selected }, ...(hasTokens && { series }) });
    return true;
  };
  const themeCharts = () => {
    const charts = [...document.querySelectorAll(".fev-chart")];
    return charts.length > 0 && charts.map(themeChart).every(Boolean);
  };

  document.addEventListener("DOMContentLoaded", () => {
    const whenMounted = () => {
      if (themeCharts()) mark(links()[0]);
      else requestAnimationFrame(whenMounted);
    };
    whenMounted();
    // Quasar switches this class for the toggle and for OS changes.
    let dark = null;
    new MutationObserver(() => {
      const now = body().classList.contains("body--dark");
      if (now !== dark) themeCharts();
      dark = now;
    }).observe(body(), { attributeFilter: ["class"] });
  });
})();
