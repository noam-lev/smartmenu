/**
 * Returns a same-origin relative path that is safe to redirect to after login.
 * Anything else (absolute URLs, protocol-relative `//host`, `/\host`, control
 * characters) falls back to "/".
 */
export function safeNextPath(nextPath: string | null | undefined): string {
  if (!nextPath || !nextPath.startsWith("/")) {
    return "/";
  }
  // "//host" and "/\host" are treated by browsers as protocol-relative URLs.
  if (nextPath.startsWith("//") || nextPath.startsWith("/\\")) {
    return "/";
  }
  // Tabs/newlines/backslashes are stripped or normalised by URL parsers and can
  // turn a seemingly relative path into an external one.
  if (/[\u0000-\u001f\u007f\\]/.test(nextPath)) {
    return "/";
  }
  try {
    const base = "http://safe.invalid";
    if (new URL(nextPath, base).origin !== base) {
      return "/";
    }
  } catch {
    return "/";
  }
  return nextPath;
}
