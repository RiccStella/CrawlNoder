'use strict';
const $ = (id) => document.getElementById(id);
const data = JSON.parse($('data').textContent);
const nf = (n) => n.toLocaleString('en-US');
const urls = data.urls.map((u) => new URL(u));
const root = new URL(data.start);
const page = (i) => (urls[i].host !== root.host ? urls[i].host : '') + urls[i].pathname + urls[i].search;
const section = (i) => urls[i].pathname.split('/').filter(Boolean)[0] || '';
const refs = urls.map(() => []);
data.edges.forEach(([a, b]) => refs[b].push(a));
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
function external(url, label) {
  const a = el('a', label || url);
  if (!root.host.endsWith('.example') && /^https?:\/\//i.test(url)) {
    a.href = url;
    a.rel = 'noreferrer noopener';
    a.target = '_blank';
    a.setAttribute('aria-description', 'Open ' + url + ' in a new tab.');
  }
  return a;
}
function badge(i) {
  const s = data.status[i];
  return el(
    'span',
    s,
    'status ' + (s >= 400 || s === 'Request failed' ? 'bad' : s >= 200 && s < 300 ? 'good' : ''),
  );
}
function matches(i, term) {
  return [data.urls[i], data.status[i], data.final[i], ...refs[i].map((j) => data.urls[j])].some(
    (v) => v != null && String(v).toLowerCase().includes(term.trim().toLowerCase()),
  );
}
function urlRow(i, open) {
  const row = el('div', null, 'row');
  const main = el('div');
  const link = external(data.urls[i]);
  link.className = 'target';
  main.append(link);
  if (data.final[i]) {
    const dest = el('div', 'Redirects to ', 'small muted');
    dest.append(external(data.final[i]));
    main.append(dest);
  }
  if (refs[i].length) {
    const details = el('details');
    details.open = open;
    details.append(
      el('summary', nf(refs[i].length) + ' referring ' + (refs[i].length === 1 ? 'page' : 'pages')),
    );
    details.firstElementChild.setAttribute(
      'aria-description',
      'Show or hide every page linking to this URL.',
    );
    const fill = () => {
      if (details.open && !details.dataset.filled) {
        for (const j of refs[i]) details.append(external(data.urls[j]));
        details.dataset.filled = 'yes';
      }
    };
    details.ontoggle = fill;
    fill();
    main.append(details);
  } else
    main.append(
      el(
        'div',
        data.urls[i] === data.start ? 'Starting page' : 'No referring pages found',
        'small muted',
      ),
    );
  row.append(badge(i), main);
  return row;
}
function showRows(container, ids, message, open = false) {
  container.replaceChildren();
  if (!ids.length) {
    container.append(el('div', message, 'empty'));
    return;
  }
  const more = el('button', 'Show more', 'btn');
  more.setAttribute('aria-description', 'Show the next group of up to 100 results.');
  let n = 0;
  function draw() {
    more.remove();
    for (const i of ids.slice(n, n + 100)) container.append(urlRow(i, open));
    n += 100;
    if (n < ids.length) container.append(more);
  }
  more.onclick = draw;
  draw();
}
function broken() {
  const filter = $('broken-filter');
  const update = () =>
    showRows(
      $('broken-rows'),
      data.broken.filter((i) => matches(i, filter.value)),
      data.broken.length ? 'No matching broken links.' : 'No broken links found among checked URLs.',
      true,
    );
  if (filter) filter.oninput = update;
  update();
}
function compare() {
  if (!$('groups')) return;
  const filter = $('compare-filter');
  const hints = {
    links:
      'Found in a link or used as the starting URL, but absent from the published sitemap. Check the status before adding these pages.',
    sitemap:
      'Listed in the published sitemap with no links found to them. Some pages may lie beyond the crawl limits.',
    both: 'URLs present in the published sitemap and also found through a link or used as the starting URL.',
  };
  let selected = 'links';
  const buttons = [...$('groups').children];
  const update = () => {
    buttons.forEach((b) => b.classList.toggle('active', b.dataset.group === selected));
    $('comparison-hint').textContent = hints[selected];
    const ids = data.comparison
      .filter(([i, g]) => g === selected && matches(i, filter.value))
      .map(([i]) => i);
    showRows($('compare-rows'), ids, filter.value ? 'No matching URLs.' : 'No URLs in this group.');
  };
  for (const button of buttons) {
    const g = button.dataset.group;
    button.setAttribute('aria-description', hints[g]);
    button.textContent += '  ·  ' + nf(data.comparison.filter((pair) => pair[1] === g).length);
    button.onclick = () => {
      selected = g;
      update();
    };
  }
  filter.oninput = update;
  update();
}

const colors = ['#6754e9', '#2787e7', '#0bad92', '#f18a49', '#ad63df', '#cb619e'];
const hiddenLinks = data.edges.length - data.context.length;
const extra = data.repeated.semiglobal.length - data.repeated.global.length;
function threshold(percent) {
  const total = data.visited.length;
  const limit = Math.ceil((total * percent) / 100);
  if (total < 2) return 'This view needs at least two pages to identify repeated links.';
  if (percent === 100)
    return 'Destinations linked from every crawled page (100% of ' + nf(total) + ' pages).';
  return (
    'Destinations linked from at least ' +
    percent +
    '% of crawled pages (' +
    nf(limit) +
    ' of ' +
    nf(total) +
    ' here).'
  );
}
const descriptions = {
  context:
    'Hide menu, header, sidebar and footer links to destinations linked from at least ' +
    data.thresholds.semiglobal +
    '% of pages. Keep links in page content.',
  all: 'Show all internal links, including repeated links in menus and footers.',
  sections: 'Group pages by the first part of their path, such as /blog. Thicker lines mean more links.',
  global: threshold(data.thresholds.global) + ' These often appear in menus or footers.',
  semi: threshold(data.thresholds.semiglobal) + ' Includes all Global destinations.',
};
for (const tab of $('views').children) {
  tab.setAttribute('aria-description', descriptions[tab.hash.slice(1)]);
}
const dot = (color) => {
  const node = el('i', null, 'dot');
  node.style.background = color;
  return node;
};
function graphData(view) {
  const sectionView = view === 'sections';
  const template = view === 'global' || view === 'semi';
  let pairs = view === 'context' ? data.context : data.edges;
  let ids = new Set(data.visited);
  if (sectionView) {
    ids = new Set();
    const counts = new Map();
    for (const [i, j] of pairs) {
      const a = '/' + section(i),
        b = '/' + section(j);
      const key = JSON.stringify([a, b]);
      counts.set(key, (counts.get(key) || 0) + 1);
      ids.add(a);
      ids.add(b);
    }
    pairs = Array.from(counts, ([key, n]) => [...JSON.parse(key), n]);
  } else if (template) {
    const targets = data.repeated[view === 'global' ? 'global' : 'semiglobal'];
    ids = new Set(targets.length ? ['template', ...targets] : []);
    pairs = targets.map((i) => ['template', i, refs[i].length]);
  } else {
    for (const [a, b] of pairs) {
      ids.add(a);
      ids.add(b);
    }
  }
  const label = (i) =>
    i === 'template' ? (view === 'global' ? 'Global' : 'Semi-global') : sectionView ? i : page(i);
  const group = (i) => (typeof i === 'number' ? section(i) : '');
  const nodes = new Map(
    [...ids].map((i) => [
      i,
      { id: i, name: label(i), group: group(i), incoming: [], outgoing: [], score: 0 },
    ]),
  );
  for (const [a, b, weight = 1] of pairs) {
    nodes.get(b).score += weight;
    nodes.get(a).outgoing.push([b, weight]);
    nodes.get(b).incoming.push([a, weight]);
  }
  const ranked = [...nodes.values()].sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  const visible = ranked.slice(0, 400);
  if (template && ranked.length > 400) visible[399] = nodes.get('template');
  const visibleIDs = new Set(visible.map((n) => n.id));
  pairs = pairs.filter(([a, b]) => visibleIDs.has(a) && visibleIDs.has(b));
  return { nodes, visible, ranked, pairs, sectionView, template, visibleIDs };
}

// Group related paths in stable positions. Turn on physics to explore other layouts.
function layout(g) {
  const groups = new Map();
  for (const n of g.visible) {
    if (!groups.has(n.group)) groups.set(n.group, []);
    groups.get(n.group).push(n);
  }
  const branches = g.template
    ? []
    : [...groups]
        .filter(([key, list]) => key && list.length >= 3)
        .sort((a, b) => b[1].length - a[1].length)
        .slice(0, 5)
        .map(([key]) => key);
  const buckets = [[], ...branches.map(() => [])];
  for (const n of g.visible) buckets[g.template ? 0 : branches.indexOf(n.group) + 1].push(n);
  const count = g.visible.length,
    small = $('graph').clientWidth < 540;
  const wide = small ? 1 : 1.65,
    scale = Math.max(1, Math.sqrt(count / 55));
  const legend = $('legend');
  legend.replaceChildren();
  const max = Math.max(1, ...g.visible.map((n) => n.score));
  const rendered = [];
  for (let k = 0; k < buckets.length; k++) {
    const group = buckets[k];
    if (!group.length) continue;
    const color = colors[k];
    if (branches.length) {
      const chip = el('span', k ? '/' + branches[k - 1] : 'Other');
      chip.prepend(dot(color));
      legend.append(chip);
    }
    const angle = ((k - 1) * 2 * Math.PI) / Math.max(1, branches.length) - 0.5;
    const x = k ? Math.cos(angle) * 178 * wide * scale : 0;
    const y = k ? Math.sin(angle) * 152 * scale : 0;
    const radius = branches.length ? Math.min(93 * scale, 29 * Math.sqrt(group.length)) : 195 * scale;
    const hub =
      group.find((n) => n.id === 'template') ||
      group.find((n) => (k === 0 ? n.name === '/' : n.name.replace(/\/$/, '') === '/' + n.group)) ||
      group[0];
    const ordered = [hub, ...group.filter((n) => n !== hub)];
    ordered.forEach((n, j) => {
      const ring = g.template || (!branches.length && group.length <= 12);
      const radial =
        ring || (branches.length && group.length < 14)
          ? (2 * Math.PI * (j - 1)) / Math.max(1, group.length - 1) + 0.45 * k
          : j * 2.39996;
      const r =
        j === 0
          ? 0
          : ring
            ? radius
            : radius *
              (branches.length && group.length < 14
                ? 0.83 + 0.16 * (j % 2)
                : Math.sqrt((j + 0.6) / group.length));
      const focus =
        (ring && group.length <= 12) ||
        j === 0 ||
        (!branches.length && j < Math.min(8, Math.ceil(group.length / 3)));
      const size =
        (j === 0 ? (g.template ? 31 : 19) : 6 + 10 * Math.sqrt(n.score / max)) * (small ? 1.15 : 1);
      const failed = typeof n.id === 'number' && data.broken.includes(n.id);
      n.color = failed ? '#d63349' : g.template && j === 0 ? '#2d2758' : color;
      const text = n.name === '/' ? 'Home' : j === 0 && k ? '/' + n.group : n.name;
      rendered.push({
        id: n.id,
        x: x + r * Math.cos(radial) * (branches.length ? 1.14 : wide),
        y: y + r * Math.sin(radial),
        size,
        shape: 'dot',
        label: focus ? (text.length > 23 ? text.slice(0, 21) + '…' : text) : '',
        font: {
          size: 15 * scale,
          color: '#272847',
          face: 'Arial',
          strokeWidth: 5,
          strokeColor: '#fcfcff',
          bold: true,
        },
        borderWidth: 2.5,
        color: {
          background: n.color,
          border: '#ffffff',
          highlight: { border: '#242140', background: n.color },
          hover: { border: '#262241', background: n.color },
        },
        shadow: { enabled: true, color: n.color + '38', size: 6, x: 0, y: 2 },
      });
    });
  }
  if (data.broken.some((i) => g.visibleIDs.has(i))) {
    const chip = el('span', 'Broken');
    chip.prepend(dot('#d63349'));
    legend.append(chip);
  }
  return rendered;
}
let network;
function draw(view, filter = '') {
  if (network) network.destroy();
  const g = graphData(view);
  const plot = $('graph');
  const canOpen = (i) => typeof i === 'number' && !root.host.endsWith('.example');
  function frequency(n) {
    const ratio = (100 * n.score) / Math.max(1, data.visited.length);
    return (
      'Linked from ' +
      nf(n.score) +
      ' of ' +
      nf(data.visited.length) +
      ' pages (' +
      ratio.toFixed(1) +
      '%)'
    );
  }
  function describe(n) {
    if (g.template) return n.id === 'template' ? descriptions[view] : n.name + ' · ' + frequency(n);
    return n.name + ' · ' + n.score + ' in-links · ' + n.outgoing.length + ' targets';
  }
  let description = descriptions[view];
  if (view === 'context') {
    description =
      nf(hiddenLinks) +
      (hiddenLinks === 1 ? ' repeated navigation link hidden.' : ' repeated navigation links hidden.') +
      ' Links in page content stay visible. Choose All links to see menus and footers.';
  } else if (view === 'semi') {
    description +=
      extra === 0
        ? ' Both views match for this crawl.'
        : ' This adds ' + nf(extra) + (extra === 1 ? ' destination.' : ' destinations.');
  }
  $('description').textContent = description;
  $('graph-count').textContent =
    nf(g.visible.length) +
    (g.ranked.length > 400 ? ' of ' + nf(g.ranked.length) : '') +
    ' nodes · ' +
    nf(g.pairs.length) +
    ' edges';
  $('list-title').textContent = g.sectionView
    ? 'Sections'
    : g.template
      ? 'Frequent destinations'
      : 'Pages';
  $('column-title').textContent = g.sectionView ? 'Section' : 'Page';
  $('metric').textContent = g.template ? 'Sources' : 'In-links';
  $('filter').placeholder = g.sectionView ? 'Find a section…' : 'Find a page…';
  $('filter').value = filter;
  $('tip').hidden = true;
  $('list').hidden = false;
  $('detail').hidden = true;
  plot.replaceChildren();
  const rendered = layout(g);
  const edgeColor = g.pairs.length > g.visible.length * 5 ? '#9b9dc23b' : '#adb1d1a3';
  const edges = new vis.DataSet(
    g.pairs.map(([from, to, w = 1], id) => ({
      id,
      from,
      to,
      width: 1 + Math.min(4, Math.log2(w) * 0.65),
      color: { color: edgeColor, highlight: '#7356ee', inherit: false },
      arrows: { to: { enabled: true, scaleFactor: 0.33 } },
      smooth: false,
    })),
  );
  const nodes = new vis.DataSet(rendered);
  // Scale the spring force down for densely linked sites. The default
  // ForceAtlas2 solver amplifies repulsion at high-degree menu nodes.
  const density = g.pairs.length / Math.max(1, g.visible.length);
  network = new vis.Network(
    plot,
    { nodes, edges },
    {
      layout: { improvedLayout: false, randomSeed: 23 },
      interaction: {
        hover: true,
        selectConnectedEdges: true,
        hoverConnectedEdges: false,
        multiselect: false,
        hideEdgesOnDrag: g.pairs.length > 3000,
      },
      physics: {
        enabled: false,
        solver: 'barnesHut',
        stabilization: false,
        adaptiveTimestep: false,
        timestep: 0.4,
        maxVelocity: 1.8,
        minVelocity: 0.08,
        barnesHut: {
          gravitationalConstant: -260,
          centralGravity: 0.12,
          springLength: 90,
          springConstant: 0.005 / Math.max(1, density),
          damping: 0.5,
          avoidOverlap: 0.25,
        },
      },
      edges: { selectionWidth: 1.7 },
    },
  );
  const empty = $('empty-map');
  empty.hidden = g.visible.length > 0;
  document.querySelector('.map-body').classList.toggle('empty-view', !empty.hidden);
  document.querySelector('.zoom').hidden = !empty.hidden;
  if (!empty.hidden) {
    const total = data.visited.length;
    const best = refs.reduce((max, pages) => Math.max(max, pages.length), 0);
    const heading =
      view === 'global' && total >= 2
        ? 'No destination is linked from every page.'
        : 'No matching links in this view.';
    empty.replaceChildren(el('h3', heading));
    if (g.template && best) {
      empty.append(
        el(
          'p',
          'The most common destination is linked from ' + nf(best) + ' of ' + nf(total) + ' pages.',
        ),
      );
    }
    if (view === 'global' && total >= 2) {
      const sources = new Set(data.edges.map(([source]) => source));
      const missing = data.visited.filter((i) => !sources.has(i));
      if (missing.length === 1) {
        empty.append(el('p', 'No outgoing internal links were recorded on ' + page(missing[0]) + '.'));
      } else if (missing.length) {
        empty.append(
          el('p', nf(missing.length) + ' crawled URLs had no recorded outgoing internal links.'),
        );
      }
    }
    const semi = view === 'global' && data.repeated.semiglobal.length > 0;
    const jump = el(
      'a',
      semi ? 'View Semi-global (' + nf(data.repeated.semiglobal.length) + ')' : 'View all links',
      'btn',
    );
    jump.href = semi ? '#semi' : '#all';
    jump.setAttribute('aria-description', semi ? descriptions.semi : descriptions.all);
    empty.append(jump);
  }
  const reset = $('reset');
  reset.classList.remove('changed');
  reset.onclick = () => draw(view, $('filter').value);
  // Follow the moving nodes until the user chooses a particular area to explore.
  let keepInView = true;
  const manualView = () => {
    keepInView = false;
    reset.classList.add('changed');
  };
  plot.onwheel = manualView;
  plot.ontouchmove = manualView;
  network.on('dragStart', manualView);
  function fit() {
    keepInView = true;
    network.fit({ animation: false });
  }
  fit();
  function zoom(factor) {
    manualView();
    network.moveTo({ scale: Math.max(0.025, Math.min(6, network.getScale() * factor)) });
  }
  $('plus').onclick = () => zoom(1.3);
  $('minus').onclick = () => zoom(1 / 1.3);
  $('fit').onclick = fit;
  const play = $('play');
  const current = network;
  let playing = false;
  let framePending = false;
  current.on('afterDrawing', () => {
    if (!playing || !keepInView || framePending) return;
    framePending = true;
    requestAnimationFrame(() => {
      framePending = false;
      if (network !== current || !playing || !keepInView) return;
      const center = current.getViewPosition();
      let dx = 1,
        dy = 1;
      for (const point of Object.values(current.getPositions())) {
        dx = Math.max(dx, Math.abs(point.x - center.x));
        dy = Math.max(dy, Math.abs(point.y - center.y));
      }
      const scale = Math.min((plot.clientWidth - 48) / (2 * dx), (plot.clientHeight - 48) / (2 * dy));
      if (scale > 0 && scale < current.getScale()) current.moveTo({ position: center, scale });
    });
  });
  function setPlaying(enabled) {
    playing = enabled;
    if (playing) reset.classList.add('changed');
    play.setAttribute('aria-pressed', String(enabled));
    play.firstElementChild.hidden = enabled;
    play.lastElementChild.hidden = !enabled;
    play.setAttribute(
      'aria-description',
      enabled
        ? 'Freeze the nodes here. Choose Reset layout to return them to their starting positions.'
        : 'Animate the map. Choose Reset layout at any time to put the nodes back.',
    );
    network.setOptions({ physics: { enabled } });
  }
  setPlaying(false);
  play.onclick = () => setPlaying(play.getAttribute('aria-pressed') !== 'true');
  function item(n, metric) {
    const b = el('button', null, 'item');
    b.append(dot(n.color || '#aeb3c9'), el('span', n.name, 'ell'), el('b', nf(metric)));
    b.setAttribute(
      'aria-description',
      g.template ? describe(n) : 'Inspect ' + n.name + ' and its connections.',
    );
    b.onclick = () => inspect(n.id, true);
    return b;
  }
  function rank() {
    const filter = $('filter').value.toLowerCase().trim();
    const list = $('ranking');
    list.replaceChildren();
    for (const n of g.ranked) {
      if (n.id !== 'template' && n.name.toLowerCase().includes(filter)) list.append(item(n, n.score));
    }
    if (!list.children.length) list.append(el('div', 'No matching pages.', 'empty'));
  }
  $('filter').oninput = rank;
  rank();
  function inspect(i, center = false) {
    const n = g.nodes.get(i);
    const info = $('node-info');
    $('list').hidden = true;
    $('detail').hidden = false;
    $('sidebar').scrollTop = 0;
    info.replaceChildren(el('h3', n.name));
    if (typeof i === 'number') {
      info.append(badge(i), ' ');
      if (canOpen(i)) info.append(external(data.urls[i], 'Open page ↗'));
    }
    if (g.visibleIDs.has(i)) {
      network.selectNodes([i]);
      if (center) {
        manualView();
        network.focus(i, { scale: Math.max(0.8, network.getScale()), animation: { duration: 250 } });
      }
    } else {
      network.unselectAll();
      info.append(el('p', 'Outside the top 400 shown on the map.', 'small muted'));
    }
    if (g.template && i !== 'template') {
      info.append(el('h4', frequency(n)));
      for (const ref of refs[i]) {
        const link = external(data.urls[ref], page(ref));
        link.className = 'item';
        info.append(link);
      }
      return;
    }
    for (const [heading, neighbors] of [
      ['Linked from', n.incoming],
      ['Links to', n.outgoing],
    ]) {
      info.append(el('h4', heading + ' · ' + nf(neighbors.length)));
      for (const [other, w] of neighbors) info.append(item(g.nodes.get(other), w));
    }
  }
  function close() {
    network.unselectAll();
    $('list').hidden = false;
    $('detail').hidden = true;
  }
  $('back').onclick = close;
  network.on('click', (e) => (e.nodes.length ? inspect(e.nodes[0]) : close()));
  network.on('doubleClick', (e) => {
    if (canOpen(e.nodes[0])) window.open(data.urls[e.nodes[0]], '_blank', 'noopener,noreferrer');
  });
  network.on('hoverNode', (e) => {
    const tip = $('tip'),
      pos = e.pointer.DOM;
    tip.textContent = describe(g.nodes.get(e.node));
    tip.hidden = false;
    tip.style.left = Math.max(6, Math.min(pos.x + 14, plot.clientWidth - tip.offsetWidth - 8)) + 'px';
    tip.style.top = Math.max(5, plot.offsetTop + pos.y - tip.offsetHeight - 15) + 'px';
  });
  for (const event of ['blurNode', 'dragStart', 'zoom'])
    network.on(event, () => {
      $('tip').hidden = true;
    });
}
function route() {
  const hash = location.hash.slice(1);
  const section = ['comparison', 'broken', 'exports'].includes(hash) ? hash : 'map';
  const view = Object.hasOwn(descriptions, hash) ? hash : 'context';
  for (const id of ['map', 'comparison', 'broken', 'exports']) {
    $(id).hidden = section !== id;
    $('nav-' + id).classList.toggle('active', section === id);
  }
  for (const a of $('views').children) {
    const active = a.hash === '#' + view;
    a.classList.toggle('active', active);
    if (active) a.setAttribute('aria-current', 'true');
    else a.removeAttribute('aria-current');
  }
  if (section === 'map') draw(view);
  else if (network) {
    network.destroy();
    network = null;
  }
  if (section === 'broken') broken();
  if (section === 'comparison') compare();
  if (window.innerWidth > 800) window.scrollTo(0, 0);
  else if (hash) $(section).scrollIntoView({ block: 'start' });
}
if (location.protocol === 'file:' && $('again')) $('again').remove();
window.addEventListener('hashchange', route);
let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => network?.fit({ animation: false }), 120);
});
route();
