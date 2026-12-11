import { CaseProvider } from "@/components/CaseContext";

export default function CaseLayout({ children }: { children: React.ReactNode }) {
  return <CaseProvider>{children}</CaseProvider>;
}
