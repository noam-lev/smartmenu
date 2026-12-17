import LegalPage from "../../../components/legal/LegalPage";
import { TERMS_HE, TERMS_EN } from "../../../lib/legal/terms";

export const metadata = { title: "תנאי שימוש | Tafrito" };

export default async function Page({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const { lang } = await searchParams;
  const en = lang === "en";
  return (
    <LegalPage
      lang={en ? "en" : "he"}
      title={en ? "Terms of Service" : "תנאי שימוש"}
      sections={en ? TERMS_EN : TERMS_HE}
      basePath="/terms"
    />
  );
}
