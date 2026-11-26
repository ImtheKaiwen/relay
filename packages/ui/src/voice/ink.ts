/**
 * A hex colour token plus an alpha, for canvas gradients. The CSS minifier shortens tokens
 * ("#ffffff" arrives as "#fff"), so both forms must read the same: parsing the short form as a
 * long one turned the white orb blue.
 */
export function ink(token: string, alpha: number): string {
  const hex = token.trim().replace("#", "");
  const full = hex.length <= 4 ? hex.slice(0, 3).replace(/./g, "$&$&") : hex.slice(0, 6);
  const value = Number.parseInt(full, 16);
  return `rgb(${String(value >> 16)} ${String((value >> 8) & 255)} ${String(value & 255)} / ${String(alpha)})`;
}
