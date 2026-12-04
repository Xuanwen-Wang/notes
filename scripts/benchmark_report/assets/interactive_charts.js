/* Shared self-contained SVG interactive charts for Notes benchmark reports.
 * The embedded JSON payload matches the static Matplotlib PNG/SVG exports. */
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const format = value => new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 3 }).format(value);
  const pointLabel = value => new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 }).format(value);
  const node = (tag, attrs = {}, text = '') => {
    const item = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, value);
    if (text) item.textContent = text;
    return item;
  };
  const element = (tag, cls, text) => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  };
  const niceStep = maximum => {
    const raw = Math.max(maximum, .000001) / 5;
    const power = 10 ** Math.floor(Math.log10(raw));
    return [1, 2, 2.5, 5, 10].find(v => v * power >= raw) * power;
  };
  const axisRange = (values, fromZero) => {
    const low = Math.min(...values), high = Math.max(...values);
    const padding = fromZero ? Math.max(high * .1, .000001)
      : Math.max((high - low) * .12, Math.abs(high) * .01, .000001);
    const lower = fromZero ? 0 : Math.max(0, low - padding);
    const step = niceStep(high + padding - lower);
    const minimum = Math.floor(lower / step) * step;
    const maximum = Math.max(minimum + step, Math.ceil((high + padding) / step) * step);
    return { minimum, maximum, step };
  };

  for (const figure of document.querySelectorAll('.interactive-chart')) {
    const config = JSON.parse(figure.querySelector('.chart-config').textContent);
    const frame = figure.querySelector('.chart-frame');
    const controls = figure.querySelector('.chart-controls');
    const readout = figure.querySelector('.chart-readout');
    const visible = new Set(config.initialVisible ?? config.series.map(s => s.key));
    const xs = config.series[0].x;
    const xAxis = Object.assign({
      label: '总 batch size（4 card）',
      selectLabel: '总 BS ',
      readoutPrefix: 'BS ',
      secondaryMeta: null,
    }, config.xAxis || {});
    const ratioSpec = config.ratio || null;
    const ratios = ratioSpec ? config.series.find(s => s.key === ratioSpec.numerator).y.map((value, i) =>
      value / config.series.find(s => s.key === ratioSpec.denominator).y[i]) : null;
    const ratioColor = value => {
      if (!ratioSpec) return '#2364d2';
      return value >= 1 ? (ratioSpec.aboveColor || '#2364d2') : (ratioSpec.belowColor || '#0d8d7b');
    };
    const initialTarget = config.initialX ?? config.initialBatch ?? xs[0];
    let index = Math.max(0, xs.indexOf(initialTarget));
    let labels = Boolean(config.labels), autoscale = true;
    let zeroBaseline = config.zeroBaseline ?? true;
    const choices = new Map();
    let plot, ratioPlot, marker, svg;

    const legend = element('div', 'chart-legend');
    legend.setAttribute('role', 'group');
    legend.setAttribute('aria-label', config.title + ' · 曲线选择');
    const options = element('div', 'chart-options');
    const hint = element('p', 'chart-hint', '勾选显示曲线，或点「只看」放大比较。悬停 / 轻触看数值；图上可用 ← → 切换横轴档位。');
    if (ratios) hint.textContent = '上下图悬停、点选与方向键联动。曲线筛选及纵轴设置仅影响上图；附图始终使用两端完整数据。';
    controls.append(legend, options, hint);
    const scaleNote = element('p', 'chart-scale-note');
    frame.before(scaleNote);

    for (const series of config.series) {
      const chip = element('div', 'series-chip');
      chip.style.setProperty('--series-color', series.color);
      const label = element('label', 'series-toggle');
      const input = document.createElement('input');
      input.type = 'checkbox'; input.checked = true;
      input.setAttribute('aria-label', '显示 ' + series.label);
      label.append(input, element('span', 'series-swatch' + (series.dashed ? ' dashed' : '')), document.createTextNode(series.label));
      const solo = element('button', 'series-solo', '只看');
      solo.type = 'button'; solo.setAttribute('aria-label', '只看 ' + series.label);
      chip.append(label, solo); legend.append(chip); choices.set(series.key, input);
      input.addEventListener('change', () => {
        if (input.checked) visible.add(series.key); else visible.delete(series.key);
        render();
      });
      solo.addEventListener('click', () => {
        visible.clear(); visible.add(series.key); render();
      });
    }
    const reset = element('button', 'chart-reset', '显示全部');
    reset.type = 'button'; reset.addEventListener('click', () => {
      config.series.forEach(s => visible.add(s.key)); render();
    });
    options.append(reset);
    for (const [name, initial, setter] of [
      ['显示点值', labels, value => { labels = value; }],
      ['随筛选缩放纵轴', true, value => { autoscale = value; }],
      ['纵轴从 0 开始', zeroBaseline, value => { zeroBaseline = value; }]
    ]) {
      const label = element('label', 'chart-option');
      const input = document.createElement('input'); input.type = 'checkbox'; input.checked = initial;
      input.addEventListener('change', () => { setter(input.checked); render(); });
      label.append(input, document.createTextNode(name)); options.append(label);
    }
    const selectLabel = element('label', 'batch-select-label', xAxis.selectLabel);
    const select = document.createElement('select');
    select.setAttribute('aria-label', config.title + ' · 查看横轴档位');
    for (const x of xs) { const option = element('option', '', String(x)); option.value = x; select.append(option); }
    select.value = xs[index];
    select.addEventListener('change', () => { index = xs.indexOf(Number(select.value)); selection(); });
    selectLabel.append(select); options.append(selectLabel);

    readout.setAttribute('aria-live', 'polite'); readout.setAttribute('aria-atomic', 'true');
    frame.tabIndex = 0;
    frame.setAttribute('role', 'group');
    frame.setAttribute('aria-label', config.title + '，左右方向键查看相邻档位');

    function secondaryLinesFor(xVal) {
      if (Array.isArray(xAxis.secondaryMeta) && xAxis.secondaryMeta.length) {
        return xAxis.secondaryMeta.map(item => {
          if (item.byX && Object.prototype.hasOwnProperty.call(item.byX, String(xVal))) {
            return `${item.label} ${item.byX[String(xVal)]}`;
          }
          if (typeof item.scale === 'number') {
            return `${item.label} ${xVal * item.scale}`;
          }
          return item.label || '';
        }).filter(Boolean);
      }
      return [`${xVal / 4} / card`];
    }

    function selection() {
      if (!plot) return;
      const xVal = xs[index];
      select.value = xVal;
      marker.replaceChildren(); readout.replaceChildren();
      const selected = config.series.filter(s => visible.has(s.key));
      if (!selected.length && !ratios) {
        readout.append(element('span', 'chart-empty', '已隐藏全部曲线，点击「显示全部」恢复。'));
        return;
      }
      const x = plot.x(xVal);
      marker.append(node('line', { x1: x, x2: x, y1: plot.top, y2: plot.bottom, stroke: '#9cacc0', 'stroke-dasharray': '3 5' }));
      if (ratioPlot) {
        marker.append(node('line', { x1: x, x2: x, y1: ratioPlot.top, y2: ratioPlot.bottom, stroke: '#9cacc0', 'stroke-dasharray': '3 5' }));
        svg.querySelectorAll('[data-ratio-index]').forEach(bar => {
          const active = Number(bar.getAttribute('data-ratio-index')) === index;
          bar.setAttribute('fill-opacity', active ? '1' : '.72');
          bar.setAttribute('stroke-width', active ? '2' : '0');
          bar.setAttribute('data-selected', String(active));
        });
      }
      const batch = element('div', 'readout-batch');
      batch.append(element('strong', '', xAxis.readoutPrefix + xVal));
      for (const line of secondaryLinesFor(xVal)) {
        batch.append(element('span', '', line));
      }
      readout.append(batch);
      const displaySeries = ratios
        ? config.series.filter(s => visible.has(s.key) || s.key === ratioSpec.numerator || s.key === ratioSpec.denominator)
        : selected;
      for (const series of displaySeries) {
        const value = series.y[index];
        if (visible.has(series.key)) marker.append(node('circle', { cx: x, cy: plot.y(value), r: 5, fill: series.color, stroke: '#fff', 'stroke-width': 2 }));
        const item = element('div', 'readout-value');
        item.style.setProperty('--series-color', series.color);
        item.append(element('span', '', series.label), element('strong', '', format(value)));
        item.append(element('small', '', config.unit));
        if (config.band && series.key === 'h200') item.append(element('small', '', `P10–P90：${format(config.band[1][index])}–${format(config.band[2][index])}`));
        readout.append(item);
      }
      if (ratios) {
        const value = ratios[index], delta = (value - 1) * 100;
        const item = element('div', 'readout-value readout-ratio');
        item.style.setProperty('--series-color', ratioColor(value));
        const subject = ratioSpec.compareSubject || '基准';
        item.append(element('span', '', ratioSpec.label + ' · 吞吐比值'), element('strong', '', value.toFixed(3) + '×'),
          element('small', '', Math.abs(delta) < 1e-6 ? `与 ${subject} 持平` : `相对 ${subject} ${delta > 0 ? '+' : '-'}${pointLabel(Math.abs(delta))}%`));
        readout.append(item);
      }
    }

    function render() {
      for (const [key, input] of choices) {
        input.checked = visible.has(key);
        input.closest('.series-chip').classList.toggle('is-hidden', !input.checked);
      }
      const width = Math.max(frame.clientWidth, 260), mobile = width < 600;
      const mainHeight = mobile ? 295 : 380, height = mainHeight + (ratios ? 235 : 0);
      const left = mobile ? 48 : 66, right = ratios ? 30 : 20, top = 40, bottom = mainHeight - 44;
      const xInset = ratios ? Math.min(20, (width - left - right) / xs.length / 2) : 0;
      const selected = config.series.filter(s => visible.has(s.key));
      const scaleSeries = autoscale && selected.length ? selected : config.series;
      const values = scaleSeries.flatMap(s => s.y);
      if (config.band && scaleSeries.some(s => s.key === 'h200')) values.push(...config.band[1], ...config.band[2]);
      const { minimum, maximum, step } = axisRange(values, zeroBaseline);
      const rangeText = `${ratios ? '主图' : ''}纵轴范围：${format(minimum)}–${format(maximum)}`
        + (minimum > 0 ? ' · 非零起点，突出变化趋势' : ' · 从 0 开始，比较绝对比例');
      scaleNote.textContent = rangeText;
      scaleNote.classList.toggle('is-zoomed', minimum > 0);
      plot = {
        top, bottom,
        x: value => left + xInset + (value - xs[0]) / (xs.at(-1) - xs[0]) * (width - left - right - 2 * xInset),
        y: value => bottom - (value - minimum) / (maximum - minimum) * (bottom - top),
      };
      svg = node('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': config.title,
        class: 'live-chart', 'data-y-min': minimum, 'data-y-max': maximum });
      svg.append(node('title', {}, config.title));
      svg.append(node('text', { x: left, y: 16, class: 'axis-title' }, '纵轴：' + config.unit));
      svg.append(node('desc', {}, '使用图外的曲线开关筛选，数值显示在图下。' + rangeText
        + (autoscale ? '，范围随可见曲线变化。' : '，范围按全部曲线固定。')));

      if (config.regimeSplit) {
        const sx = plot.x(config.regimeSplit.x);
        svg.append(node('rect', {
          x: sx, y: top, width: Math.max(0, width - right - sx), height: bottom - top,
          fill: '#fff7ed', opacity: '.6', 'data-regime-shade': 'right',
        }));
      }
      for (let i = 0; i <= Math.round((maximum - minimum) / step); i++) {
        const value = minimum + i * step, y = plot.y(value);
        svg.append(node('line', { x1: left, x2: width - right, y1: y, y2: y, stroke: i ? '#e8eef5' : '#bccbdd' }));
        svg.append(node('text', { x: left - 10, y: y + 4, 'text-anchor': 'end', class: 'axis-label' }, format(value)));
      }
      if (config.regimeSplit) {
        const sx = plot.x(config.regimeSplit.x);
        svg.append(node('line', {
          x1: sx, x2: sx, y1: top, y2: bottom,
          stroke: '#94a3b8', 'stroke-width': 1.3, 'stroke-dasharray': '4 4', 'data-regime-split': config.regimeSplit.x,
        }));
        if (!mobile && config.regimeSplit.leftLabel) {
          svg.append(node('text', { x: sx - 8, y: top + 14, 'text-anchor': 'end', class: 'regime-label' }, config.regimeSplit.leftLabel));
        }
        if (!mobile && config.regimeSplit.rightLabel) {
          svg.append(node('text', { x: sx + 8, y: top + 14, 'text-anchor': 'start', class: 'regime-label regime-right' }, config.regimeSplit.rightLabel));
        }
      }
      const skip = mobile ? 3 : 1;
      xs.forEach((x, i) => {
        if (i % skip && i !== xs.length - 1) return;
        svg.append(node('text', { x: plot.x(x), y: height - 22, 'text-anchor': 'middle', class: 'axis-label' }, String(x)));
      });
      svg.append(node('text', { x: (left + width - right) / 2, y: height - 2, 'text-anchor': 'middle', class: 'axis-title' }, xAxis.label));
      if (config.band && visible.has('h200')) {
        const [x, low, high] = config.band;
        const points = x.map((v, i) => `${plot.x(v)},${plot.y(high[i])}`).concat(x.map((v, i) => `${plot.x(v)},${plot.y(low[i])}`).reverse());
        svg.append(node('polygon', { points: points.join(' '), fill: '#0d8d7b', opacity: '.09', 'data-band': 'h200' }));
      }
      const labelSeries = selected.length === 1
        ? selected
        : selected.filter(s => s.labelPoints !== undefined ? s.labelPoints : !s.dashed);
      const labelableKeys = new Set(labelSeries.map(s => s.key));
      const showPointIndex = i => !mobile || i === 0 || i === xs.length - 1 || (i % skip === 0 && xs.length - 1 - i >= skip);
      for (const series of selected) {
        const group = node('g', { 'data-series': series.key });
        const points = series.x.map((x, i) => `${plot.x(x)},${plot.y(series.y[i])}`);
        group.append(node('polyline', { points: points.join(' '), fill: 'none', stroke: series.color,
          'stroke-width': series.dashed ? 1.8 : 2.8, 'stroke-dasharray': series.dashed ? '6 5' : 'none', 'stroke-linejoin': 'round' }));
        series.x.forEach((x, i) => {
          group.append(node('circle', { cx: plot.x(x), cy: plot.y(series.y[i]), r: mobile ? 2.5 : 3.5,
            fill: '#fff', stroke: series.color, 'stroke-width': 1.8 }));
          if (labels && labelableKeys.has(series.key) && showPointIndex(i)) {
            const anchor = i === 0 ? 'start' : i === xs.length - 1 ? 'end' : 'middle';
            const yVal = series.y[i];
            const peers = labelSeries.filter(s => s.key !== series.key).map(s => s.y[i]);
            const abovePeers = peers.filter(v => v > yVal);
            const belowPeers = peers.filter(v => v < yVal);
            let offset;
            if (!abovePeers.length) {
              offset = -10;
            } else if (!belowPeers.length) {
              offset = 17;
            } else {
              const gapAbove = Math.min(...abovePeers) - yVal;
              const gapBelow = yVal - Math.max(...belowPeers);
              offset = gapAbove >= gapBelow ? -10 : 17;
            }
            const labelX = i === xs.length - 1 ? plot.x(x) - 7 : plot.x(x);
            group.append(node('text', { x: labelX, y: plot.y(yVal) + offset,
              'text-anchor': anchor, fill: series.color, class: 'point-value' }, pointLabel(yVal)));
          }
        });
        svg.append(group);
      }
      if (!selected.length) svg.append(node('text', { x: width / 2, y: (top + bottom) / 2, 'text-anchor': 'middle', class: 'axis-title' }, '请选择至少一条曲线'));
      if (ratios) {
        const ratioTop = bottom + 72, ratioBottom = height - 44;
        const range = axisRange([...ratios, 1], true);
        const barWidth = Math.min(30, (plot.x(xs[1]) - plot.x(xs[0])) * .5);
        ratioPlot = {
          top: ratioTop, bottom: ratioBottom,
          y: value => ratioBottom - value / range.maximum * (ratioBottom - ratioTop),
        };
        const group = node('g', { class: 'ratio-panel', 'data-ratio-max': range.maximum });
        group.append(node('rect', { x: left, y: ratioTop - 8, width: width - left - right,
          height: ratioBottom - ratioTop + 8, rx: 6, fill: '#f7faff' }));
        if (config.regimeSplit) {
          const sx = plot.x(config.regimeSplit.x);
          group.append(node('rect', { x: sx, y: ratioTop - 8, width: Math.max(0, width - right - sx),
            height: ratioBottom - ratioTop + 8, fill: '#fff7ed', opacity: '.45' }));
          group.append(node('line', { x1: sx, x2: sx, y1: ratioTop - 8, y2: ratioBottom,
            stroke: '#94a3b8', 'stroke-width': 1.2, 'stroke-dasharray': '4 4' }));
        }
        group.append(node('text', { x: left, y: ratioTop - 30, class: 'ratio-title' }, ratioSpec.label + ' · 吞吐比值（倍）'));
        if (!mobile && ratioSpec.legendHint) group.append(node('text', { x: width - right, y: ratioTop - 30, 'text-anchor': 'end', class: 'axis-title' },
          ratioSpec.legendHint));
        for (let i = 0; i <= Math.round(range.maximum / range.step); i++) {
          const value = i * range.step, y = ratioPlot.y(value);
          group.append(node('line', { x1: left, x2: width - right, y1: y, y2: y, stroke: i ? '#e4ecf6' : '#bccbdd' }));
          group.append(node('text', { x: left - 10, y: y + 4, 'text-anchor': 'end', class: 'axis-label' }, format(value) + '×'));
        }
        const ratioLabels = node('g');
        const baseline = ratioPlot.y(1);
        ratios.forEach((value, i) => {
          const x = plot.x(xs[i]), y = ratioPlot.y(value);
          const bar = node('rect', { x: x - barWidth / 2, y, width: barWidth, height: ratioBottom - y,
            rx: 3, fill: ratioColor(value), stroke: ratioColor(value), 'data-ratio-index': i, 'data-ratio': value });
          bar.append(node('title', {}, `${xAxis.readoutPrefix}${xs[i]} · ${ratioSpec.label}：${value.toFixed(3)}×`));
          group.append(bar);
          if (labels && showPointIndex(i)) {
            const insideBar = barWidth >= 24 && value < 1 && (y - baseline) < 18 && (ratioBottom - y) >= 22;
            ratioLabels.append(node('text', {
              x, y: insideBar ? y + 13 : y - 8, 'text-anchor': 'middle',
              fill: insideBar ? '#ffffff' : ratioColor(value),
              class: 'point-value ratio-value' + (insideBar ? ' ratio-inside' : ''),
            }, value.toFixed(2) + '×'));
          }
        });
        group.append(node('line', { x1: left, x2: width - right, y1: baseline, y2: baseline,
          stroke: '#687c95', 'stroke-width': 1.2, 'stroke-dasharray': '4 4', 'data-ratio-baseline': 1 }));
        group.append(ratioLabels);
        group.append(node('text', { x: width - right - 4, y: baseline - 8, 'text-anchor': 'end',
          class: 'point-value', fill: '#49617c' }, ratioSpec.baselineLabel || '1× · 吞吐持平'));
        svg.append(group);
      }
      marker = node('g', { class: 'chart-selection', 'pointer-events': 'none' }); svg.append(marker);
      frame.replaceChildren(svg); selection();
    }
    function point(event) {
      const rect = svg.getBoundingClientRect();
      const x = (event.clientX - rect.left) * svg.viewBox.baseVal.width / rect.width;
      const next = xs.reduce((best, value, i) => Math.abs(plot.x(value) - x) < Math.abs(plot.x(xs[best]) - x) ? i : best, 0);
      if (next !== index) { index = next; selection(); }
    }
    frame.addEventListener('pointermove', event => { if (event.pointerType !== 'touch') point(event); });
    frame.addEventListener('pointerdown', point);
    frame.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      index = event.key === 'Home' ? 0 : event.key === 'End' ? xs.length - 1
        : Math.min(xs.length - 1, Math.max(0, index + (event.key === 'ArrowRight' ? 1 : -1)));
      selection();
    });
    render();
    new ResizeObserver(render).observe(frame);
    figure.classList.add('is-interactive');
  }
})();
