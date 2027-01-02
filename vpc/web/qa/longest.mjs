// The longest texts that can come (visual-check.md 1), the same set for every scene: a layout that holds these holds the usual ones.

export const LONGEST = {
  pc: 'a-computer-of-twenty',                                                          // the name of a PC: 20
  path: `/home/ajay/${'a-folder-with-a-long-name/'.repeat(6)}report-12.pdf`,                // 180, with its ending
  wifi: 'The longest network name of all!',                                             // 32
  unit: 'a-very-long-service-name-that-takes-the-whole-row-of-a-list-and-more.service'.padEnd(80, 'x').slice(0, 80),
  kannada: 'ವರದಿ ಕಡತದ ಬಹಳ ಉದ್ದವಾದ ಹೆಸರು - ಅಂತಿಮ ಪ್ರತಿ.pdf',
  arabic: 'تقرير_الملف_ذو_الاسم_الطويل_جدا_النسخة_النهائية.pdf',
  figure: 999_999_999,
};

const TEXTS = { name: 'kannada', title: 'arabic', label: 'unit', mount: 'path', path: 'path', ssid: 'wifi', unit: 'unit', line: 'path', host: 'pc' };

/** The same data with every name, path and figure at its longest; topics that are functions stay what they are. */
export function stretch(value, key = '') {
  if (Array.isArray(value)) return value.map((one) => stretch(one, key));
  if (typeof value === 'function') return value;
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([name, one]) => [name, stretch(one, name)]));
  if (typeof value === 'string' && TEXTS[key]) return LONGEST[TEXTS[key]];
  return typeof value === 'number' && /bytes|total|used|size|count|rss/.test(key) ? LONGEST.figure : value;
}

/** A scene's `set` with the longest data in the topics of each PC. The PC names are the app's own and stay. */
export const longer = (set = {}) => ({
  ...set,
  pcs: Object.fromEntries(Object.entries(set.pcs ?? {}).map(([name, options]) => [name, { ...options, ...(options.topics ? { topics: stretch(options.topics) } : {}) }])),
});
