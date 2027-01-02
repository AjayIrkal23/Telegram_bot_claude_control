/** What a name and a password of the web login must be (contracts 25.1): the PC checks the same, and its list of common ones. */
export function nameWrong(name: string): string | null {
  return /^[a-z0-9._@-]{3,64}$/i.test(name) ? null : '3 to 64 characters: small letters, digits, . _ - @.';
}

export function passwordWrong(password: string, name: string): string | null {
  const text = password.normalize('NFC');
  const length = [...text].length;
  if (length < 12) return 'At least 12 characters.';
  if (length > 128) return 'At most 128 characters.';
  if (name && text.toLowerCase() === name.toLowerCase()) return 'The name stands in it.';
  return repeats(text) ? 'That is one character, or a row like 123456, again and again.' : null;
}

/** One character, or a straight run such as 123456, written one time after the other. */
function repeats(text: string): boolean {
  const codes = [...text].map((one) => one.codePointAt(0)!);
  return codes.some((_, at) => {
    const size = at + 1;
    if (codes.length % size !== 0 || codes.some((code, i) => code !== codes[i % size])) return false;
    const unit = codes.slice(0, size);
    const step = size > 1 ? unit[1] - unit[0] : 0;
    return size === 1 || (Math.abs(step) === 1 && unit.every((code, i) => i === 0 || code - unit[i - 1] === step));
  });
}
