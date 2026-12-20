import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { LANG_COOKIE, pickLandingLocale } from "@/lib/landingSeo";

/** `/` sends each visitor to their language: saved choice, then Accept-Language, else English. */
export default async function HomePage() {
  const cookieStore = await cookies();
  const headerStore = await headers();
  redirect(
    `/${pickLandingLocale(cookieStore.get(LANG_COOKIE)?.value, headerStore.get("accept-language"))}`,
  );
}
