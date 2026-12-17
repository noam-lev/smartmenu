import LegalPage from "../../../components/legal/LegalPage";
import { PRIVACY_HE, PRIVACY_EN } from "../../../lib/legal/privacy";

export const metadata = { title: "מדיניות פרטיות | Tafrito" };

export default async function Page({ searchParams }: { searchParams: Promise<{ lang?: string }> }) {
  const { lang } = await searchParams;
  const en = lang === "en";
  return (
    <LegalPage
      lang={en ? "en" : "he"}
      title={en ? "Privacy Policy" : "מדיניות פרטיות"}
      sections={en ? PRIVACY_EN : PRIVACY_HE}
      basePath="/privacy"
    />
  );
}
