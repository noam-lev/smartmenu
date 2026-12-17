import StartWizard from "../../../../components/start/StartWizard";

export const metadata = { title: "Create your digital menu | Tafrito" };

export default async function ResumeStartPage({ params }: { params: Promise<{ draftId: string }> }) {
  const { draftId } = await params;
  return <StartWizard draftId={draftId} />;
}
