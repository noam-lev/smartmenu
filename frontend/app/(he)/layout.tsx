import { RootShell } from "../../components/RootShell";

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <RootShell lang="he" dir="rtl">
      {children}
    </RootShell>
  );
}
