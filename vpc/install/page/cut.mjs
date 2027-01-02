// Runs inside the page (look.mjs): what leaves the window, is cut off, too low to tap, too pale to read, or lies over
// another thing. Not shipped.
export const cut = () => {
  const found = [];
  const phone = window.innerWidth < 600;
  const wide = document.documentElement.scrollWidth - window.innerWidth;
  if (wide > 0) found.push(`the page is ${wide}px wider than the window`);

  const canvas = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
  const paint = (colours) => {
    canvas.clearRect(0, 0, 1, 1);
    for (const one of colours) {
      canvas.fillStyle = one;
      canvas.fillRect(0, 0, 1, 1);
    }
    return [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const light = (rgb) => rgb.map((c) => c / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const behind = (node) => {
    const all = [];
    for (let one = node; one; one = one.parentElement) all.unshift(getComputedStyle(one).backgroundColor);
    return all;
  };

  for (const node of document.body.querySelectorAll('*')) {
    if (node.closest('.sr') || node.closest('[hidden]') || node.closest('noscript') || node instanceof SVGElement) continue;
    const box = node.getBoundingClientRect();
    if (!box.width || !box.height) continue;
    const name = `${node.tagName.toLowerCase()}.${node.className} "${node.textContent.trim().slice(0, 40)}"`;
    const style = getComputedStyle(node);
    if (box.right > window.innerWidth + 0.5 || box.left < -0.5) found.push(`${name} leaves the window`);
    if (node.tagName !== 'INPUT' && style.display !== 'inline' && !['auto', 'scroll'].includes(style.overflowX)
      && node.clientWidth > 0 && node.scrollWidth > node.clientWidth + 1) found.push(`${name} is cut off`);
    const button = node.tagName === 'BUTTON';
    if (button && box.height < (phone ? 43.5 : 31.5)) found.push(`${name} is ${box.height}px high`);
    if (button && box.height > 60 && !node.closest('.menu')) found.push(`${name} breaks into lines`);
    if ([...node.childNodes].some((one) => one.nodeType === 3 && one.textContent.trim())) {
      const back = behind(node), below = light(paint(back)), ink = light(paint([...back, style.color]));
      const contrast = (Math.max(ink, below) + 0.05) / (Math.min(ink, below) + 0.05);
      if (contrast < 4.5) found.push(`${name} has a contrast of ${contrast.toFixed(2)}`);
      if (parseFloat(style.fontSize) < 13) found.push(`${name} is ${style.fontSize} small`);
    }
  }

  const able = [...document.querySelectorAll('button, a, input')].filter((one) => one.offsetParent && !one.closest('.stays'));
  able.forEach((one, i) => able.slice(i + 1).forEach((other) => {
    const [a, b] = [one, other].map((each) => (each.closest('label.choice') || each).getBoundingClientRect());
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1 && !one.closest('label')) {
      found.push(`"${one.textContent || one.id}" lies over "${other.textContent || other.id}"`);
    }
  }));
  return found;
};
