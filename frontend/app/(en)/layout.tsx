import { RootShell } from "../../components/RootShell";

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <RootShell lang="en" dir="ltr">
      {children}
    </RootShell>
  );
}
