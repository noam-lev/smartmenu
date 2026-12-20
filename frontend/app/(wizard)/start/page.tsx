import StartWizard from "../../../components/start/StartWizard";

export const metadata = { title: "Create your digital menu | Tafrito" };

export default async function StartPage({ searchParams }: { searchParams: Promise<{ mode?: string }> }) {
  const { mode } = await searchParams;
  // ?mode=login opens the "Log in" tab; anything else is a new sign-up.
  return <StartWizard initialIntent={mode === "login" ? "login" : "signup"} />;
}
