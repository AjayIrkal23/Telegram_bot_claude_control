const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

export function mix(from: string, to: string, share: number): string {
  const end = rgb(to);
  return `#${rgb(from).map((v, i) => Math.round(v * (1 - share) + end[i] * share).toString(16).padStart(2, '0')).join('')}`;
}
