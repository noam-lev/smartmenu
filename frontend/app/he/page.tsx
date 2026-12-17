import { TafritoLandingPage } from "@/components/marketing/TafritoLandingPage";
import { landingMetadata } from "@/lib/landingSeo";

export const metadata = landingMetadata("he");

export default function Landing() {
  return <TafritoLandingPage initialLocale="he" />;
}
