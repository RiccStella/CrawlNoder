const $ = (id) => document.getElementById(id);
const branch = (x, y, color, angle, label) => {
  let content =
    '<path d="M280 280 Q' +
    (x - 24) +
    ' 280 ' +
    x +
    ' ' +
    y +
    '" fill="none" stroke="' +
    color +
    '" stroke-opacity=".57" stroke-width="2.5"/>';
  for (let i = 0; i < 6; i++) {
    const a = angle + (i - 2.5) * 0.74,
      r = [59, 106, 65, 89, 53, 75][i];
    const X = x + Math.cos(a) * r,
      Y = y + Math.sin(a) * r;
    content +=
      '<path d="M' +
      x +
      ' ' +
      y +
      ' L' +
      X +
      ' ' +
      Y +
      '" stroke="' +
      color +
      '" stroke-opacity=".49" stroke-width="2"/><circle cx="' +
      X +
      '" cy="' +
      Y +
      '" r="' +
      (6 + (i % 3) * 2) +
      '" fill="' +
      color +
      '" stroke="white" stroke-width="2.5"/>';
  }
  content +=
    '<circle cx="' +
    x +
    '" cy="' +
    y +
    '" r="25" fill="' +
    color +
    '" opacity=".12"/><circle cx="' +
    x +
    '" cy="' +
    y +
    '" r="16" fill="' +
    color +
    '" stroke="white" stroke-width="3"/>';
  if (label)
    content +=
      '<g transform="translate(' +
      (x - 36) +
      ' ' +
      (y + 23) +
      ')"><rect width="72" height="25" rx="7" stroke="#dfdff2" fill="white"/><text x="36" y="17" text-anchor="middle" font-size="13" font-family="monospace" fill="#373654">' +
      label +
      '</text></g>';
  $('branches').insertAdjacentHTML('beforeend', content);
};
branch(158, 161, '#4987ec', -2.35, '/blog');
branch(370, 123, '#9a64e9', -1.15, '/about');
branch(432, 305, '#10ac93', 0.06, '/docs');
branch(289, 435, '#ec9360', 1.55, '/shop');
branch(118, 344, '#6960dc', 2.8, '');
let abort;
async function run(demo) {
  abort = new AbortController();
  $('go').disabled = $('demo').disabled = true;
  $('progress').hidden = false;
  $('error').textContent = $('message').textContent = '';
  $('count').textContent = 'Starting crawl…';
  try {
    const settings = {
      demo,
      site: $('site').value,
      pages: $('pages').value,
      depth: $('depth').value,
      query: $('query').checked,
      linksOnly: !$('compare').checked,
      subdomains: $('subdomains').checked,
    };
    const response = await fetch('/crawl', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
      signal: abort.signal,
    });
    if (!response.ok) throw Error((await response.json()).error || 'The crawl could not start.');
    let pending = '';
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw Error('The crawl ended before a report was saved.');
      pending += value;
      const lines = pending.split('\n');
      pending = lines.pop();
      for (const line of lines) {
        const item = JSON.parse(line);
        if (item.error) throw Error(item.error);
        if (item.path) {
          location.assign(item.path);
          return;
        }
        $('message').textContent = item.message;
        $('count').textContent = item.count ? 'Crawling · ' + item.count + ' pages' : 'Starting crawl…';
      }
    }
  } catch (error) {
    $('error').textContent = error.name === 'AbortError' ? 'Crawl stopped.' : error.message;
  } finally {
    $('progress').hidden = true;
    $('go').disabled = $('demo').disabled = false;
  }
}
$('form').onsubmit = (e) => {
  e.preventDefault();
  run(false);
};
$('demo').onclick = () => run(true);
$('stop').onclick = () => abort?.abort();
