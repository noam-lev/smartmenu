import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { DINER_LANG_COOKIE, parseAcceptLanguage } from "./lib/browserLocale";
import { isLocaleCode } from "./lib/locales";
import { resolveWizardLang } from "./lib/resolveLang";
import { createServerClientWithRequest } from "./utils/supabase/server";

function isProtectedAdminRoute(pathname: string): boolean {
  return /^\/[^/]+\/admin(?:\/.*)?$/.test(pathname);
}

function isWizardRoute(pathname: string): boolean {
  return pathname === "/start" || pathname.startsWith("/start/") || pathname === "/auth/reset";
}

export async function middleware(request: NextRequest) {
  const requestHeaders = new Headers(request.headers);
  if (isWizardRoute(request.nextUrl.pathname)) {
    requestHeaders.set(
      "x-tf-lang",
      resolveWizardLang(
        request.nextUrl.searchParams.get("lang"),
        request.cookies.get("tf_lang")?.value,
        request.headers.get("accept-language"),
      ),
    );
  }
  // Site pages (restaurant menu, admin): an explicit ?lang= sets <html lang/dir> on the server.
  const requestedLang = request.nextUrl.searchParams.get("lang");
  // Without ?lang= the diner's saved choice (cookie), then the browser's language, picks it on first
  // paint; the page corrects it once it knows which languages the restaurant supports.
  const pathname = request.nextUrl.pathname;
  if (!isWizardRoute(pathname)) {
    if (isLocaleCode(requestedLang)) {
      requestHeaders.set("x-tf-site-lang", requestedLang);
    } else if (pathname.startsWith("/restaurants/") || pathname.endsWith("/waiter") || isProtectedAdminRoute(pathname)) {
      const saved = request.cookies.get(DINER_LANG_COOKIE)?.value;
      const guess = isLocaleCode(saved) ? saved : parseAcceptLanguage(request.headers.get("accept-language"))[0];
      if (guess) requestHeaders.set("x-tf-site-lang", guess);
    }
  }
  const response = NextResponse.next({
    request: {
      headers: requestHeaders,
    },
  });

  let supabaseBundle: ReturnType<typeof createServerClientWithRequest>;
  try {
    supabaseBundle = createServerClientWithRequest(request, response);
  } catch {
    return response;
  }
  const { supabase, getResponse } = supabaseBundle;

  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (isProtectedAdminRoute(request.nextUrl.pathname) && !user) {
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/login";
    loginUrl.search = "";
    loginUrl.searchParams.set(
      "next",
      `${request.nextUrl.pathname}${request.nextUrl.search}`,
    );
    return NextResponse.redirect(loginUrl);
  }

  return getResponse();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};

